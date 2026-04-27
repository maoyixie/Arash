#include <stdint.h>
#include <stddef.h>
#include "/src/testdir/build/lua-master/source/lua.h"
#include "/src/testdir/build/lua-master/source/lauxlib.h"
#include "/src/testdir/build/lua-master/source/lualib.h"

int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size)
{
    if (size < 3 * sizeof(int))
    {
        return 0;
    }

    lua_State *L = luaL_newstate();
    lua_State *L1 = luaL_newstate();

    if (L == NULL || L1 == NULL)
    {
        if (L)
            lua_close(L);
        if (L1)
            lua_close(L1);
        return 0;
    }

    int n = *(int *)data;
    data += sizeof(int);
    size -= sizeof(int);

    n = (n % 200);

    luaL_openlibs(L);
    luaL_openlibs(L1);

    if (!lua_checkstack(L, n))
    {
        lua_close(L);
        lua_close(L1);
        return 0;
    }

    if (!lua_checkstack(L1, n))
    {
        lua_close(L);
        lua_close(L1);
        return 0;
    }

    for (int i = 0; i < n; ++i)
    {
        if (size > 0)
        {
            lua_pushnumber(L, *data);
            lua_pushnumber(L1, *data);
            data++;
            size--;
        }
        else
        {
            lua_pushnumber(L, i);
            lua_pushnumber(L1, i);
        }
    }

    lua_close(L);
    lua_close(L1);

    return 0;
}
