"""The host's shutdown order in host/driver/HHMain.cpp: SetDLLIFace(NULL) before the Lua VM is closed (the exe's order).

The exe keeps its one Lua VM alive across SetDLLIFace(NULL), so a game DLL may still use the engine's Lua there (a
proxy DLL makes its Lua values inert through CallCFunction and frees its Lua thread at SetDLLIFace(NULL)); a host
that closes Lua first leaves that DLL a dangling lua_State. Lua is closed while the DLL is still mapped and the
database connections are still open (its __gc metamethods include DLL and database code). A source check: no game,
no build.
"""
from pathlib import Path
import re
import unittest

REPO = Path(__file__).resolve().parents[2]
MAIN = REPO / 'host' / 'driver' / 'HHMain.cpp'


def shutdown_block():
    text = MAIN.read_text(encoding='utf-8', errors='replace')
    start = text.index('HHSetPhase("shutdown");')
    end = text.index('HH_TIMING("shutdown");', start)
    return text[start:end]


def position(block, pattern):
    hits = [m.start() for m in re.finditer(pattern, block)]
    if len(hits) != 1:
        raise AssertionError(f'{pattern!r}: {len(hits)} matches in the shutdown block, expected 1')
    return hits[0]


class ShutdownOrderTest(unittest.TestCase):
    def setUp(self):
        self.block = shutdown_block()
        self.at = {name: position(self.block, pattern) for name, pattern in {
            'end_game': r'HHEndNewGame\(',
            'uninit': r'pContext->Uninit\(\)',
            'set_db_null': r'pContext->SetGameDatabase\(NULL\)',
            'set_dll_iface_null': r'pContext->SetDLLIFace\(NULL\)',
            'lua_close': r'pScripts->Shutdown\(\)',
            'localization': r'dbs\.ShutdownLocalization\(\)',
            'free_library': r'FreeLibrary\(hGame\)',
            'db_close': r'dbs\.Close\(\)',
        }.items()}

    def assertBefore(self, a, b):
        self.assertLess(self.at[a], self.at[b], f'{a} must come before {b}')

    def test_the_game_ends_while_lua_is_open(self):
        self.assertBefore('end_game', 'lua_close')
        self.assertBefore('uninit', 'lua_close')

    def test_set_dll_iface_null_before_lua_close(self):
        self.assertBefore('uninit', 'set_dll_iface_null')
        self.assertBefore('set_db_null', 'set_dll_iface_null')
        self.assertBefore('set_dll_iface_null', 'lua_close')

    def test_lua_closes_while_the_dll_and_databases_live(self):
        self.assertBefore('lua_close', 'localization')
        self.assertBefore('lua_close', 'free_library')
        self.assertBefore('lua_close', 'db_close')
        self.assertBefore('free_library', 'db_close')


if __name__ == '__main__':
    unittest.main()
