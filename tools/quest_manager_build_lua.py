"""CI-only build of a portable Lua 5.1.5 compiler with static bit32.

No downloads or tool installation in the Quest Manager GUI. The runner
provides MSVC x64; source archives are independently hash-pinned.
Only trusted source is compiled, never a private world export.
"""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import zipfile

LUA_HASH="2640fc56a795f29d28ef15e13c34a47e223960b0240e8cb0a82d9b0738695333"
BIT_HASH="5d820979918637c2b86e1b0a55002bcfc2fa649469bc50e47aa954ea9fde499d"
MAX_SOURCE=4*1024*1024

def checked(path,expected):
    path=Path(path)
    if not path.is_file() or path.stat().st_size>MAX_SOURCE:
        raise RuntimeError("Missing or oversized pinned source archive")
    data=path.read_bytes()
    if hashlib.sha256(data).hexdigest()!=expected:
        raise RuntimeError("Pinned compiler source checksum mismatch")
    return data

def untar(data,target):
    with tarfile.open(fileobj=io.BytesIO(data),mode="r:*") as archive:
        entries=archive.getmembers()
        if len(entries)>1000 or sum(x.size for x in entries)>16*1024*1024:
            raise RuntimeError("Oversized source archive")
        if any(not (x.isfile() or x.isdir()) for x in entries):
            raise RuntimeError("Unexpected source archive member")
        archive.extractall(target,filter="data")

def zip_entries(archive):
    entries=archive.infolist()
    if len(entries)>1000 or sum(x.file_size for x in entries)>16*1024*1024:
        raise RuntimeError("Oversized bit32 source archive")
    seen=set()
    for member in entries:
        name=member.filename.rstrip("/")
        parts=name.split("/")
        if (not name or any(not p or p in (".","..") or p[-1] in (" ",".") for p in parts)
                or any(c in name for c in (":",chr(92),chr(0)))
                or name.casefold() in seen
                or member.flag_bits&1
                or (member.external_attr>>16)&0o170000 not in (0,0o100000,0o040000)):
            raise RuntimeError("Unsafe or duplicate source archive member")
        seen.add(name.casefold())
    return entries

def unzip_source(archive,target):
    for member in zip_entries(archive):
        if member.is_dir():continue
        dest=target/Path(member.filename)
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open("xb") as out:out.write(archive.read(member))

def unpack_rock(data,target):
    # The pinned bit32 5.3.5-1 rockspec names v0.9.zip and
    # lua-compat-5.3-0.9. A source rock is itself a ZIP wrapper.
    with zipfile.ZipFile(io.BytesIO(data)) as rock:
        items=zip_entries(rock)
        archives=[x for x in items if x.filename.lower().endswith((".zip",".tar.gz",".tgz",".tar.bz2",".tar.xz"))]
        if len(archives)==1:
            member=archives[0]
            payload=rock.read(member)
            if member.filename.lower().endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(payload)) as source:
                    unzip_source(source,target)
            else:untar(payload,target)
        elif not archives:
            unzip_source(rock,target)
        else:raise RuntimeError("Ambiguous bit32 source archive")

def only(root,name):
    paths=list(root.rglob(name))
    if len(paths)!=1 or not paths[0].is_file():
        raise RuntimeError("Unexpected pinned source layout: "+name)
    return paths[0]

def build(lua_archive,bit_archive,target):
    if os.name!="nt":raise RuntimeError("This builder requires a Windows MSVC x64 runner")
    target=Path(target).resolve()
    if target.exists():raise RuntimeError("Choose a new build directory")
    lua_data=checked(lua_archive,LUA_HASH);bit_data=checked(bit_archive,BIT_HASH)
    cl=shutil.which("cl.exe")
    if not cl:raise RuntimeError("MSVC developer environment missing")
    with tempfile.TemporaryDirectory(prefix="nq-portable-lua-") as temporary:
        work=Path(temporary)
        lua_root=work/"lua";lua_root.mkdir()
        bit_root=work/"bit";bit_root.mkdir()
        untar(lua_data,lua_root);unpack_rock(bit_data,bit_root)
        src=only(lua_root,"linit.c").parent
        bit=only(bit_root,"lbitlib.c")
        compat=only(bit_root,"compat-5.3.h").parent
        # Preload the linked library, rather than resolve a DLL from user paths.
        init=src/"linit.c";original=init.read_text(encoding="ascii")
        anchor="static const luaL_Reg lualibs[] = {"
        tail="    lua_call(L, 1, 0);\n  }\n}"
        if original.count(anchor)!=1 or original.count(tail)!=1:
            raise RuntimeError("Unexpected Lua initialization source")
        modified=original.replace(anchor,"extern int luaopen_bit32(lua_State *L);\n"+anchor)
        modified=modified.replace(tail,"    lua_call(L, 1, 0);\n  }\n"
            '  lua_getglobal(L, "package");\n'
            '  lua_getfield(L, -1, "preload");\n'
            '  lua_pushcfunction(L, luaopen_bit32);\n'
            '  lua_setfield(L, -2, "bit32");\n'
            '  lua_pop(L, 2);\n}')
        init.write_text(modified,encoding="ascii")
        files=sorted(p for p in src.glob("*.c") if p.name not in ("luac.c","print.c"))
        if len(files)<25 or not any(p.name=="lua.c" for p in files):
            raise RuntimeError("Incomplete Lua sources")
        exe=work/"lua.exe"
        subprocess.run([cl,"/nologo","/O2","/MT","/D_CRT_SECURE_NO_WARNINGS",
                        "/DLUA_COMPAT_BITLIB","/I"+str(src),"/I"+str(compat),
                        *map(str,files),str(bit),"/Fe:"+str(exe),"/link","/MACHINE:X64"],
                       cwd=work,check=True,timeout=180)
        # Do not allow ambient LUA_INIT or search paths to satisfy this test.
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(("LUA_","NQ_"))}
        env["LUA_PATH"]="";env["LUA_CPATH"]=""
        probe="assert(_VERSION=='Lua 5.1'); local b=require('bit32'); assert(b.band(4294967295,255)==255); assert(b.bxor(170,85)==255); assert(b.lshift(1,31)==2147483648); assert(b.rshift(4294967295,31)==1); io.write('NQ_PORTABLE_LUA51_BIT32_PASS')"
        check=subprocess.check_output([str(exe),"-e",probe],cwd=work,env=env,timeout=15)
        if check!=b"NQ_PORTABLE_LUA51_BIT32_PASS":raise RuntimeError("Portable compiler probe failed")
        target.mkdir()
        shutil.copy2(exe,target/"lua.exe")
        shutil.copy2(only(lua_root,"COPYRIGHT"),target/"LUA-COPYRIGHT.txt")
        shutil.copy2(only(bit_root,"LICENSE"),target/"BIT32-LICENSE.txt")
        # Source provenance and exact output checksum; not a code signature.
        metadata={"format":"nq-portable-lua-build-v1","lua":"5.1.5","luaSourceSha256":LUA_HASH,
                  "bit32":"5.3.5-1","bit32SourceSha256":BIT_HASH,
                  "compilerSha256":hashlib.sha256(exe.read_bytes()).hexdigest(),"architecture":"windows-x64",
                  "staticBit32":True}
        (target/"compiler-build.json").write_text(json.dumps(metadata,sort_keys=True,indent=2)+"\n",encoding="ascii")
        print(check.decode("ascii"))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("lua_archive");parser.add_argument("bit_archive");parser.add_argument("output")
    args=parser.parse_args()
    build(args.lua_archive,args.bit_archive,args.output)
