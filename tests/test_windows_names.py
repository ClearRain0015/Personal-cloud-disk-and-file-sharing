from django.core.exceptions import ValidationError
from django.test import SimpleTestCase

from drive.validators import file_name, name_key


class WindowsNameTests(SimpleTestCase):
    def test_preserves_legal_names(self):
        for name in (
            "会议纪要：第一期.txt", "《草稿》＜＞：＂／＼｜？＊．.txt", " COM1.txt", "COM0.txt",
            "NUL.txt", "CON.txt", "COM1.txt", "Aux .txt", "Lpt³.txt", "CONIN$", "ConOut$.txt",
            ".temp", "e\u0301.txt", "\u200d\ue000\u2028\x7f.txt", "\u3000", "&amp; &lt;.txt",
        ):
            with self.subTest(name=name):
                self.assertEqual(file_name(name)[0], name)

    def test_rejects_windows_forbidden_ascii_characters_and_controls(self):
        for char in r'/\<>:"|?*' + "\x00\x01\x1f\ud800":
            name = f"会议{char}纪要.txt"
            with self.subTest(name=name), self.assertRaises(ValidationError):
                file_name(name)

    def test_rejects_empty_reserved_and_ascii_endings(self):
        for name in ("", "Nul", ".", "..", "notes.txt ", "notes.txt."):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                file_name(name)

    def test_uses_utf16_length_including_extension(self):
        for name in ("字" * 251 + ".txt", "😀" * 125 + "字.txt"):
            self.assertEqual(file_name(name)[0], name)
        for name in ("字" * 252 + ".txt", "😀" * 126 + ".txt"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                file_name(name)

    def test_duplicate_keys_match_the_reference_ntfs_volume(self):
        for left, right in (("abc", "ABC"), ("résumé", "RÉSUMÉ"), ("σ", "Σ"), ("ᾀ", "ᾈ")):
            with self.subTest(left=left, right=right):
                self.assertEqual(name_key(f"{left}.txt"), name_key(f"{right}.TXT"))
        for left, right in (("Ａ", "A"), ("é", "e\u0301"), ("ß", "ss"), ("ς", "σ"),
                            ("µ", "Μ"), ("ı", "i"), ("K", "K"), ("𐐨", "𐐀")):
            with self.subTest(left=left, right=right):
                self.assertNotEqual(name_key(f"{left}.txt"), name_key(f"{right}.txt"))
