#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Catch Qt 5 syntax errors even when Node accepts the embedded JavaScript.

This is a build-host smoke test, not a phone runtime dependency. On Linux
x86-64 with Qt 5.15 libraries it calls the actual QQmlComponent parser.
The deliberately nonexistent import prevents us from accidentally loading
a UI or evaluating application code; parsing precedes import resolution.
On other build hosts the targeted source regression still runs.
"""
import ctypes as C
import ctypes.util
import os
from pathlib import Path
import platform
import re
import sys

def source_regression():
    source=Path('app/Main.qml').read_text()
    # "short" is a reserved token for Qt 5's JS lexer, although Node accepts it.
    assert not re.search(r'function\s+\w+\s*\([^)]*\bshort\b[^)]*\)',source), 'Qt 5 reserves short in function parameters'

def native_syntax():
    if sys.platform!='linux' or platform.machine() not in ('x86_64','amd64'):
        print('Native QML syntax check skipped: requires a Linux x86-64 Qt 5.15 build host')
        return
    core_name=C.util.find_library('Qt5Core')
    qml_name=C.util.find_library('Qt5Qml')
    if not core_name or not qml_name:
        print('Native QML syntax check skipped: Qt 5 libraries unavailable')
        return
    core=C.CDLL(core_name, mode=C.RTLD_GLOBAL)
    qml=C.CDLL(qml_name, mode=C.RTLD_GLOBAL)
    version=core.qVersion
    version.restype=C.c_char_p
    version=version().decode('ascii')
    if not version.startswith('5.15.'):
        print('Native QML syntax check skipped: expected Qt 5.15 ABI')
        return
    # Public Qt 5 C++ ABI on Linux x86-64, used only in the build test.
    # Opaque, aligned storage avoids requiring the optional Qt dev headers.
    p=C.c_void_p
    def function(lib,name,args,result=None):
        f=getattr(lib,name)
        f.argtypes=args
        f.restype=result
        return f
    app=C.create_string_buffer(4096)
    argc=C.c_int(1)
    argv=(C.c_char_p*2)(b'openexpress-qml-check',None)
    flags=sum(int(n)<<shift for n,shift in zip(version.split('.'),(16,8,0)))
    function(core,'_ZN16QCoreApplicationC1ERiPPci',[p,p,p,C.c_int])(app,C.byref(argc),argv,flags)
    engine=C.create_string_buffer(4096)
    function(qml,'_ZN10QQmlEngineC1EP7QObject',[p,p])(engine,None)
    def parse(data):
        component=C.create_string_buffer(4096)
        function(qml,'_ZN13QQmlComponentC1EP10QQmlEngineP7QObject',[p,p,p])(component,engine,None)
        ba=C.create_string_buffer(64)
        url=C.create_string_buffer(64)
        data=b'import OpenExpressSyntaxCheckOnly 1.0\n'+data
        function(core,'_ZN10QByteArrayC1EPKci',[p,C.c_char_p,C.c_int])(ba,data,len(data))
        function(core,'_ZN4QUrlC1Ev',[p])(url)
        function(qml,'_ZN13QQmlComponent7setDataERK10QByteArrayRK4QUrl',[p,p,p])(component,ba,url)
        status=function(qml,'_ZNK13QQmlComponent6statusEv',[p],C.c_int)(component)
        # QString is returned indirectly on this ABI. QArrayData's offset
        # and UTF-16 element count identify the exact diagnostic text.
        err=C.create_string_buffer(64)
        function(qml,'_ZNK13QQmlComponent11errorStringEv',[p,p])(err,component)
        ptr=C.c_void_p.from_buffer(err).value
        count=C.c_int.from_address(ptr+4).value
        offset=C.c_ssize_t.from_address(ptr+16).value
        assert 0<=count<1_000_000 and 0<=offset<1024, 'Unexpected Qt string ABI'
        text=C.string_at(ptr+offset,count*2).decode('utf-16-le')
        function(qml,'_ZN13QQmlComponentD1Ev',[p])(component)
        # Qt is expected to stop at module resolution, not a parse error.
        errors=[line for line in text.splitlines() if line.strip()]
        only_imports=status==3 and bool(errors) and all(re.fullmatch(r':\d+ module ".+" is not installed',line) for line in errors)
        return only_imports,text
    valid=b'import QtQuick 2.12\nItem { function f(summaryText) { return summaryText } }'
    invalid=b'import QtQuick 2.12\nItem { function f(short) { return short } }'
    assert parse(valid)[0], 'Qt 5 syntax probe failed on valid input'
    good,err=parse(invalid)
    assert not good and 'Expected token' in err, 'Native probe did not reproduce 0.39.0 syntax failure'
    for path in sorted(Path('app').glob('*.qml')):
        good,err=parse(path.read_bytes())
        assert good, f'Native Qt 5 syntax check failed: {path}\n{err}'
        print(f'{path}: Qt {version} syntax OK')
    # The intentionally missing imports mean this does not prove Lomiri
    # runtime behavior. The process exits without creating application UI.
    print('Native Qt 5 QML parser: all files passed; 0.39.0 reserved-token regression reproduced')

if __name__=='__main__':
    source_regression()
    native_syntax()
