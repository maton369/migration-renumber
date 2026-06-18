# migration-renumber

PR で追加した DB マイグレーションの**採番衝突を CI で自動解決**する汎用ツール。

並行する複数 PR がそれぞれ次の連番（例 `0005_*`）を付けると、片方が main にマージされた
瞬間、もう片方は番号が衝突／逆順になり手で付け替える必要がある。このツールは
その付け替えを CI が肩代わりする。どのプロジェクトにも `uses:` 一行で組み込める。

## 対象とする命名方式

**ファイル名の先頭の数値プレフィックスで適用順序が決まる**マイグレーション。

- ✅ Flyway (`V5__add_users.sql`… ※区切りが `__` でも可)、golang-migrate
  (`0005_add_users.up.sql` / `.down.sql`)、goose(sequential)、dbmate、自前の
  `0005_add_users.sql` / `NN_説明.sql` など
- ✅ `.up.sql` / `.down.sql` のペア、同一バージョンの複数ファイルもまとめて採番
- ❌ **Django / Alembic** など「ファイル内の依存チェーン（down_revision 等）で順序が
  決まる」方式は対象外。ファイル名を変えても順序は直らないため。

> タイムスタンプ命名（`20260618120000_*`）なら衝突自体がほぼ起きないので、新規プロジェクト
> ではそちらも検討を。本ツールは既存の連番運用を維持したまま衝突だけ自動解決したい場合向け。

## 仕組み

1. base ブランチ（既定は PR の base = main）にある最大バージョンを調べる
2. PR で**追加**されたマイグレーションのバージョンがそれと衝突／逆順なら、
   `max(base)+1` から相対順序を保って振り直す
3. `fix` モードなら `git mv` してコミットし、PR ブランチへ push し直す

bot（`GITHUB_TOKEN`）の push は GitHub の仕様で新たなワークフローを再起動しないため、
**無限ループにならない**。

## 使い方

1. 利用側リポジトリに [`examples/migration-renumber.yml`](./examples/migration-renumber.yml)
   を `.github/workflows/` としてコピー
2. `dir:` を自分のマイグレーションディレクトリに変更
3. 完了（Secret 不要）

```yaml
on:
  pull_request:
    types: [opened, synchronize, reopened]
permissions:
  contents: write
jobs:
  renumber:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with: { ref: ${{ github.head_ref }}, fetch-depth: 0 }
      - uses: maton369/migration-renumber@v1
        with:
          dir: db/migrations
```

### 入力

| 名前 | 必須 | 既定 | 説明 |
|---|---|---|---|
| `dir` | ✅ | – | マイグレーションディレクトリ |
| `base_ref` | – | `origin/<PR base>` | 比較対象 ref |
| `padding` | – | 既存から推定 | ゼロ埋め桁数の固定 |
| `mode` | – | `fix` | `fix`=自動採番 / `check`=検出のみ（衝突で失敗） |
| `commit_message` | – | `chore(migrations): renumber...` | コミットメッセージ |
| `push` | – | `true` | コミットを PR ブランチへ push するか |

## ローカル / 手動実行

```bash
# 検証のみ（衝突があれば exit 1）
python3 renumber.py --dir db/migrations --base-ref origin/main
# 自動採番（実際にリネーム）
python3 renumber.py --dir db/migrations --base-ref origin/main --apply
```

依存なし（Python 3 標準ライブラリ + git のみ）。

## 注意 / 制限

- **同一リポジトリの PR 向け**。fork からの PR は既定の `GITHUB_TOKEN` で fork ブランチへ
  push できないため `fix` の push は失敗する（`mode: check` を使うか PAT を渡す）。
- ファイル内にバージョン文字列を持つ方式（Django/Alembic）は非対象。
- 採番のみを行い、SQL の中身は一切変更しない。

## 開発

```bash
python3 -m unittest discover -s tests
```
