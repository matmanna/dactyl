local t = dofile((arg[0]:match("^(.*/)") or "./") .. "check.lua")
t.rows{
  { "tobit wraps", bit.tobit, { 0xffffffff }, { -1 } },
  { "tobit past 2^32", bit.tobit, { 2 ^ 32 + 5 }, { 5 } },
  { "tobit rounds to even", bit.tobit, { 2.5 }, { 2 } },
  { "tobit rounds up", bit.tobit, { 3.5 }, { 4 } },
  { "bnot", bit.bnot, { 0 }, { -1 } },
  { "band", bit.band, { 0xff00, 0x0ff0, 0x0f00 }, { 0x0f00 } },
  { "band one", bit.band, { 7 }, { 7 } },
  { "bor", bit.bor, { 1, 2, 4 }, { 7 } },
  { "bxor", bit.bxor, { 5, 3 }, { 6 } },
  { "bxor sign", bit.bxor, { -1, 1 }, { -2 } },
  { "lshift", bit.lshift, { 1, 31 }, { -2147483648 } },
  { "lshift mod 32", bit.lshift, { 1, 33 }, { 2 } },
  { "rshift", bit.rshift, { -1, 28 }, { 15 } },
  { "rshift zero", bit.rshift, { -1, 0 }, { -1 } },
  { "arshift", bit.arshift, { -16, 2 }, { -4 } },
  { "rol", bit.rol, { 0x12345678, 8 }, { 0x34567812 } },
  { "ror", bit.ror, { 0x12345678, 8 }, { 0x78123456 } },
  { "bswap", bit.bswap, { 0x12345678 }, { 0x78563412 } },
  { "tohex", bit.tohex, { -1 }, { "ffffffff" } },
  { "tohex short", bit.tohex, { 0x1234, 2 }, { "34" } },
  { "tohex upper", bit.tohex, { 0xab, -4 }, { "00AB" } },
}
t.errors{
  { "nil", bit.band, { { n = 1 } }, "number expected" },
  { "none", bit.bnot, {}, "number expected" },
}
t.done("bit")
