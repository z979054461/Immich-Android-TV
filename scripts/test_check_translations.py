#!/usr/bin/env python3
"""Offline resource fixtures for the Android translation check."""
from pathlib import Path
import tempfile
import unittest

from check_translations import check_res, placeholders


class TranslationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.res = Path(directory.name)
        self.write("values", '<string name="title">Hello %s</string>')

    def write(self, folder, body, filename="strings.xml"):
        path = self.res / folder / filename
        path.parent.mkdir(exist_ok=True)
        path.write_text(f"<resources>{body}</resources>", encoding="utf-8")

    def test_shared_chinese_and_region_can_split_keys_across_files(self):
        self.write("values", '<string name="photo">Photo</string>', "gallery.xml")
        self.write("values-zh", '<string name="title">你好 <b>%1$s</b></string>', "shared.xml")
        self.write("values-zh-rCN", '<string name="photo">照片</string>')
        self.assertEqual(check_res(self.res, {"zh-rCN"}), [])

    def test_bad_shared_key_is_checked_even_if_overridden(self):
        self.write("values-zh", '<string name="title">你好 %d</string>')
        self.write("values-zh-rCN", '<string name="title">你好 %s</string>')
        self.assertIn("placeholder mismatch", check_res(self.res)[0])

    def test_extra_and_missing_keys_in_new_locale(self):
        self.write("values-b+zh+Hans+CN", '<string name="other">其他</string>')
        errors = "\n".join(check_res(self.res))
        self.assertIn("extra key string/other", errors)
        self.assertIn("missing key string/title", errors)

    def test_removed_locale_and_non_language_folders(self):
        for folder in ("values-v23", "values-night", "values-car", "values-fr-night"):
            self.write(folder, "<style name='Theme'/>", "styles.xml")
        self.assertEqual(check_res(self.res), [])
        self.assertIn("missing locale values-zh-rCN", check_res(self.res, {"zh-rCN"})[0])

    def test_xml_error_has_file_and_line(self):
        for folder in ("values", "values-ru", "values-v23"):
            self.write(folder, "<string>", "broken.xml")
        errors = [e for e in check_res(self.res) if "broken.xml: XML error" in e]
        self.assertEqual(len(errors), 3)
        self.assertTrue(all("line 1" in e for e in errors))

    def test_duplicate_key_across_files(self):
        self.write("values", '<item type="string" name="title">%d</item>', "other.xml")
        self.assertIn("duplicate key string/title", check_res(self.res)[0])

    def test_untranslated_references_constants_and_unformatted_text(self):
        self.write("values", """
            <string name="title" formatted="false">%s</string>
            <string name="internal" translatable="false">EN</string>
            <string-array name="list"><item>@string/title</item></string-array>
            <string-array name="ids" translatable="false"><item>1</item></string-array>
        """)
        self.write("values-fr", '<string name="title" formatted="false">100 %</string>')
        self.assertEqual(check_res(self.res), [])

    def test_placeholder_order_width_date_relative_and_escapes(self):
        self.assertEqual(placeholders("%s %% %04d%n %<x %3$tY"),
                         placeholders("%3$tY %2$x %1$s %2$d 100%"))
        self.assertEqual(placeholders("%%d %%s 100%"), [])
        with self.assertRaises(ValueError):
            placeholders("%<d")

    def test_changed_type_index_or_repetition_is_rejected(self):
        self.write("values", '<string name="title">%1$s %2$d</string>')
        for text in ("%d %s", "%1$s %3$d", "%1$s", "%1$s %2$d %2$d", "%%s %2$d"):
            with self.subTest(text=text):
                self.write("values-fr", f'<string name="title">{text}</string>')
                self.assertIn("placeholder mismatch", check_res(self.res)[0])

    def test_plural_categories_can_vary_but_formats_must_match(self):
        self.write("values", """<plurals name="years">
            <item quantity="one">%d year</item>
            <item quantity="other">%d years</item>
        </plurals>""")
        self.write("values-zh", '<plurals name="years"><item quantity="other">%d 年</item></plurals>')
        self.assertEqual(check_res(self.res), [])
        self.write("values-ru", """<plurals name="years">
            <item quantity="few">%s года</item>
            <item quantity="other">%d лет</item>
        </plurals>""")
        self.assertIn("years[few] placeholder mismatch", check_res(self.res)[0])

    def test_array_length_and_each_item(self):
        self.write("values", '<string-array name="items"><item>%1$d</item><item>X</item></string-array>')
        self.write("values-ru", '<string-array name="items"><item>%s</item></string-array>')
        errors = "\n".join(check_res(self.res))
        self.assertIn("array length", errors)
        self.assertIn("items[0] placeholder mismatch", errors)


if __name__ == "__main__":
    unittest.main()
