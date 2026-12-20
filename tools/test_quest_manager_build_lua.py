"""CI-only synthetic archive tests for the portable Lua source builder."""
import io
import tempfile
import unittest
from pathlib import Path
import zipfile

from quest_manager_build_lua import unpack_rock

def zipped(files):
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,"w",compression=zipfile.ZIP_DEFLATED) as archive:
        for name,data in files:archive.writestr(name,data)
    return stream.getvalue()

class PortableSourceTests(unittest.TestCase):
    def test_nested_source_zip(self):
        inner=zipped([("lua-compat-5.3-0.9/lbitlib.c",b"synthetic C"),
                      ("lua-compat-5.3-0.9/c-api/compat-5.3.h",b"synthetic header")])
        rock=zipped([("bit32-5.3.5-1.rockspec",b"fixture"),("v0.9.zip",inner)])
        with tempfile.TemporaryDirectory() as folder:
            unpack_rock(rock,Path(folder))
            self.assertEqual((Path(folder)/"lua-compat-5.3-0.9/lbitlib.c").read_bytes(),b"synthetic C")

    def test_nested_unsafe_member_refused(self):
        for name in ("../outside.c","/absolute.c","C:/absolute.c","a/../outside.c"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as folder:
                rock=zipped([("v0.9.zip",zipped([(name,b"fixture")]))])
                with self.assertRaises(RuntimeError):unpack_rock(rock,Path(folder))

    def test_ambiguous_nested_archive_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            rock=zipped([("v0.9.zip",zipped([("fixture.c",b"1")])),("other.zip",zipped([("fixture.c",b"2")]))])
            with self.assertRaises(RuntimeError):unpack_rock(rock,Path(folder))

if __name__=="__main__":unittest.main()
