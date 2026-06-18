#!/usr/bin/env python3
"""Renumber sequentially-prefixed DB migration files to resolve PR ordering conflicts.

対象: ファイル名の先頭の数値プレフィックスで適用順序が決まるマイグレーション
      （例: 0005_add_users.sql, 0005_add_users.up.sql / .down.sql, 20260618_x.sql）。
      Flyway / golang-migrate / goose(sequential) / dbmate などが該当。

非対象: Django / Alembic のように「ファイル内の依存チェーン」で順序が決まる方式
        （ファイル名を変えるだけでは順序が直らない）。

仕組み:
  base ブランチ（main 等）に既にある最大バージョンを調べ、PR で「追加」された
  マイグレーションのバージョンがそれと衝突 / 逆順なら、max(base)+1 から順に
  振り直す。.up/.down のペアや同一バージョンの複数ファイルはまとめて同じ番号へ。
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
from dataclasses import dataclass

VERSION_RE = re.compile(r"^(\d+)(.*)$")


@dataclass(frozen=True)
class MigFile:
    path: str       # リポジトリルートからの相対パス
    version: int    # 先頭数値プレフィックスの整数値
    width: int      # プレフィックスの桁数（ゼロ埋め幅）
    rest: str       # ファイル名のうちプレフィックス以降（区切り+説明+拡張子）


def parse_migration(path: str) -> "MigFile | None":
    """パスから MigFile を作る。先頭が数字でなければ None。"""
    name = os.path.basename(path)
    m = VERSION_RE.match(name)
    if not m:
        return None
    return MigFile(path=path, version=int(m.group(1)), width=len(m.group(1)), rest=m.group(2))


def plan_renumber(base_versions, added, padding=None):
    """純粋関数: 採番のし直しが必要なファイルの (old_path, new_path) リストを返す。

    base_versions: base ブランチに既にあるバージョン整数の集合
    added:         この PR で追加された MigFile のリスト
    padding:       ゼロ埋め桁数（None なら既存から推定）
    """
    added = [a for a in added if a is not None]
    if not added:
        return []

    max_base = max(base_versions) if base_versions else 0
    added_versions = sorted({a.version for a in added})

    # 追加分が全て base の最大より大きければ順序衝突なし → 何もしない
    if min(added_versions) > max_base:
        return []

    width = padding or max([a.width for a in added] + [len(str(max_base))] + [4])

    # 相対順序を保ったまま max_base+1 から振り直す
    mapping = {}
    nxt = max_base + 1
    for v in added_versions:
        mapping[v] = nxt
        nxt += 1

    plan = []
    for a in added:
        newv = mapping[a.version]
        new_name = f"{str(newv).zfill(width)}{a.rest}"
        new_path = os.path.join(os.path.dirname(a.path), new_name)
        if new_path != a.path:
            plan.append((a.path, new_path))
    return plan


# ---- git 連携（CI / ローカル実行用） ---------------------------------------

def _git(*args):
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def base_versions_from_git(base_ref: str, directory: str):
    out = _git("ls-tree", "-r", "--name-only", base_ref, "--", directory)
    versions = []
    for line in out.splitlines():
        mf = parse_migration(line)
        if mf:
            versions.append(mf.version)
    return versions


def added_from_git(base_ref: str, directory: str):
    out = _git(
        "diff", "--name-only", "--diff-filter=A", f"{base_ref}...HEAD", "--", directory
    )
    res = []
    for line in out.splitlines():
        mf = parse_migration(line)
        if mf:
            res.append(mf)
    return res


def apply_plan(plan):
    """git mv で実際にリネームする。未追跡なら os.rename + git add にフォールバック。"""
    for old, new in plan:
        os.makedirs(os.path.dirname(new) or ".", exist_ok=True)
        try:
            _git("mv", old, new)
        except subprocess.CalledProcessError:
            os.rename(old, new)
            _git("add", new)


def main(argv=None):
    p = argparse.ArgumentParser(description="Renumber sequentially-prefixed migration files.")
    p.add_argument("--dir", required=True, help="マイグレーションディレクトリ")
    p.add_argument("--base-ref", default="origin/main", help="比較対象の base ref (default: origin/main)")
    p.add_argument("--padding", type=int, default=None, help="ゼロ埋め桁数（省略時は既存から推定）")
    p.add_argument("--apply", action="store_true", help="実際にリネームする（指定なしは検証のみ）")
    args = p.parse_args(argv)

    base_versions = base_versions_from_git(args.base_ref, args.dir)
    added = added_from_git(args.base_ref, args.dir)
    plan = plan_renumber(base_versions, added, padding=args.padding)

    if not plan:
        print("OK: マイグレーションの採番は順序どおりです（変更不要）。")
        return 0

    print("採番のし直しが必要なマイグレーション:")
    for old, new in plan:
        print(f"  {old}  ->  {new}")

    if args.apply:
        apply_plan(plan)
        print(f"{len(plan)} 件をリネームしました。")
        return 0

    print("\n--apply を付けると自動でリネームします。", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
