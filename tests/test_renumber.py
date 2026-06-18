import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from renumber import MigFile, parse_migration, plan_renumber  # noqa: E402


def mig(path):
    return parse_migration(path)


class TestParse(unittest.TestCase):
    def test_basic(self):
        m = mig("db/migrations/0005_add_users.sql")
        self.assertEqual((m.version, m.width, m.rest), (5, 4, "_add_users.sql"))

    def test_paired_up_down(self):
        u = mig("db/0007_x.up.sql")
        d = mig("db/0007_x.down.sql")
        self.assertEqual((u.version, u.rest), (7, "_x.up.sql"))
        self.assertEqual((d.version, d.rest), (7, "_x.down.sql"))

    def test_timestamp(self):
        m = mig("db/20260618120000_add.sql")
        self.assertEqual(m.version, 20260618120000)
        self.assertEqual(m.width, 14)

    def test_non_numeric_is_none(self):
        self.assertIsNone(mig("db/migrations/schema.sql"))
        self.assertIsNone(mig("db/migrations/README.md"))


class TestPlan(unittest.TestCase):
    def test_no_conflict_added_after_base(self):
        base = {1, 2, 3}
        added = [mig("m/0004_a.sql")]
        self.assertEqual(plan_renumber(base, added), [])

    def test_collision_with_base_max(self):
        base = {1, 2, 3, 4}
        added = [mig("m/0004_a.sql")]
        self.assertEqual(plan_renumber(base, added), [("m/0004_a.sql", "m/0005_a.sql")])

    def test_out_of_order_below_base_max(self):
        base = {1, 2, 7}
        added = [mig("m/0005_a.sql")]
        self.assertEqual(plan_renumber(base, added), [("m/0005_a.sql", "m/0008_a.sql")])

    def test_paired_files_same_new_version(self):
        base = {1, 2, 3}
        added = [mig("m/0003_x.up.sql"), mig("m/0003_x.down.sql")]
        self.assertEqual(
            sorted(plan_renumber(base, added)),
            sorted([
                ("m/0003_x.up.sql", "m/0004_x.up.sql"),
                ("m/0003_x.down.sql", "m/0004_x.down.sql"),
            ]),
        )

    def test_multiple_added_preserve_relative_order(self):
        base = {1, 2, 5}
        added = [mig("m/0003_a.sql"), mig("m/0004_b.sql")]
        self.assertEqual(
            plan_renumber(base, added),
            [("m/0003_a.sql", "m/0006_a.sql"), ("m/0004_b.sql", "m/0007_b.sql")],
        )

    def test_partial_conflict_keeps_noncolliding_number(self):
        # 追加 5 は衝突、9 は衝突せず。5->8, 9 は据え置き(9->9 なので plan に出ない)
        base = {1, 2, 7}
        added = [mig("m/0005_a.sql"), mig("m/0009_b.sql")]
        self.assertEqual(plan_renumber(base, added), [("m/0005_a.sql", "m/0008_a.sql")])

    def test_padding_normalized_on_conflict(self):
        # 1桁 5 が base 最大 5 と衝突 → 6 に振り直し、既存4桁に合わせて正規化
        base = {1, 2, 3, 4, 5}
        added = [mig("m/5_a.sql")]
        self.assertEqual(plan_renumber(base, added), [("m/5_a.sql", "m/0006_a.sql")])

    def test_empty_base(self):
        added = [mig("m/0001_a.sql")]
        self.assertEqual(plan_renumber(set(), added), [])

    def test_no_added(self):
        self.assertEqual(plan_renumber({1, 2, 3}, []), [])


if __name__ == "__main__":
    unittest.main()
