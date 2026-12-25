// the calls of ghostty-vt/src/lib.rs that take or return structs, flattened for blood, plus the callbacks
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

typedef struct { const uint8_t *ptr; size_t len; } Str;
typedef struct { uint16_t rows, columns; uint32_t cell_width, cell_height; } SizeReport;
typedef struct {
  uint16_t conformance_level, features[64];
  size_t num_features;
  uint16_t device_type, firmware_version, rom_cartridge;
  uint32_t unit_id;
} DeviceAttributes;
typedef struct { uint16_t mode; bool value; } ModeConfig;
typedef struct { size_t size; void *node; uint16_t x, y; } GridRef;
typedef struct { int32_t tag; union { struct { uint16_t x; uint32_t y; } coord; uint64_t pad[2]; } value; } Point;
typedef struct { size_t size; GridRef start, end; bool rectangle; } Selection;
typedef struct { uint64_t total, offset, len; } Scrollbar;
typedef struct { size_t size; bool cursor, style, hyperlink, protection, kitty_keyboard, charsets; } ScreenExtra;
typedef struct { size_t size; bool palette, modes, scrolling_region, tabstops, pwd, keyboard; ScreenExtra screen; } TerminalExtra;
typedef struct { size_t size; int32_t emit; bool unwrap, trim; TerminalExtra extra; const Selection *selection; } FormatterOptions;

int32_t ghostty_terminal_new(const void *, void **, uint16_t, uint16_t);
void ghostty_terminal_free(void *);
int32_t ghostty_terminal_set(void *, int32_t, const void *);
int32_t ghostty_terminal_get(void *, int32_t, void *);
void ghostty_terminal_vt_write(void *, const uint8_t *, size_t);
int32_t ghostty_terminal_vt_write_until_ground(void *, const uint8_t *, size_t, size_t *);
int32_t ghostty_terminal_continuation_alloc(void *, const void *, uint8_t **, size_t *);
int32_t ghostty_color_scheme_report_encode(int32_t, uint8_t *, size_t, size_t *);
int32_t ghostty_terminal_resize(void *, uint16_t, uint16_t, uint32_t, uint32_t);
int32_t ghostty_terminal_grid_ref(void *, Point, GridRef *);
int32_t ghostty_grid_ref_row(const GridRef *, uint64_t *);
int32_t ghostty_row_get(uint64_t, int32_t, void *);
int32_t ghostty_formatter_terminal_new(const void *, void **, void *, FormatterOptions);
int32_t ghostty_formatter_format_alloc(void *, const void *, uint8_t **, size_t *);
void ghostty_formatter_free(void *);
void ghostty_free(const void *, uint8_t *, size_t);
int32_t ghostty_snapshot_encode_alloc(void *, const void *, uint8_t **, size_t *);
int32_t ghostty_snapshot_decoder_new_buf(const void *, void **, const uint8_t *, size_t);
int32_t ghostty_snapshot_decoder_decode(void *, void **);
void ghostty_snapshot_decoder_free(void *);
int32_t ghostty_key_encoder_new(const void *, void **);
void ghostty_key_encoder_free(void *);
void ghostty_key_encoder_setopt_from_terminal(void *, void *);
void ghostty_key_encoder_setopt(void *, int32_t, const void *);
int32_t ghostty_key_encoder_encode(void *, void *, uint8_t *, size_t, size_t *);
int32_t ghostty_key_event_new(const void *, void **);
void ghostty_key_event_free(void *);
void ghostty_key_event_set_action(void *, int32_t);
void ghostty_key_event_set_key(void *, int32_t);
void ghostty_key_event_set_mods(void *, uint16_t);
void ghostty_key_event_set_utf8(void *, const uint8_t *, size_t);
void ghostty_key_event_set_unshifted_codepoint(void *, uint32_t);

typedef struct {
  void *raw;
  uint8_t *answers;
  size_t len, cap;
  uint8_t *made; // the last thing formatted, until dcb_copy takes it
  size_t made_len;
  uint32_t cell_w, cell_h;
  bool dark, title_changed;
  size_t version_len;
  uint8_t version[128];
} Term;

static void answer(Term *t, const uint8_t *data, size_t len) {
  if (t->len + len > t->cap) {
    t->cap = (t->len + len) * 2;
    t->answers = realloc(t->answers, t->cap);
    if (!t->answers) abort();
  }
  memcpy(t->answers + t->len, data, len);
  t->len += len;
}

static void on_write(void *raw, void *ud, const uint8_t *data, size_t len) { (void)raw; answer(ud, data, len); }
static void on_title(void *raw, void *ud) { (void)raw; ((Term *)ud)->title_changed = true; }
static Str on_version(void *raw, void *ud) { (void)raw; Term *t = ud; return (Str){t->version, t->version_len}; }
static bool on_size(void *raw, void *ud, SizeReport *out) {
  Term *t = ud;
  uint16_t cols = 0, rows = 0;
  ghostty_terminal_get(raw, 1, &cols);
  ghostty_terminal_get(raw, 2, &rows);
  *out = (SizeReport){rows, cols, t->cell_w, t->cell_h};
  return true;
}
static bool on_scheme(void *raw, void *ud, int32_t *out) { (void)raw; *out = ((Term *)ud)->dark; return true; }
static bool on_attributes(void *raw, void *ud, DeviceAttributes *out) {
  (void)raw; (void)ud;
  *out = (DeviceAttributes){.conformance_level = 62, .features = {22}, .num_features = 1, .device_type = 1, .firmware_version = 10};
  return true;
}

// a color below zero leaves what was there
void dcb_display(Term *t, int64_t fg, int64_t bg, int64_t cursor, uint32_t cell_w, uint32_t cell_h) {
  int64_t given[3] = {fg, bg, cursor};
  bool changed = false;
  for (int i = 0; i < 3; i++) {
    if (given[i] < 0) continue;
    uint8_t c[3] = {given[i] >> 16, given[i] >> 8, given[i]}, old[3] = {0};
    changed |= ghostty_terminal_get(t->raw, 22 + i, old) != 0 || memcmp(old, c, 3) != 0;
    ghostty_terminal_set(t->raw, 11 + i, c);
  }
  if (bg >= 0) t->dark = ((bg >> 16 & 255) * 299 + (bg >> 8 & 255) * 587 + (bg & 255) * 114) / 1000 < 128;
  if (cell_w || cell_h) { t->cell_w = cell_w; t->cell_h = cell_h; }
  ModeConfig reports = {2031, false};
  ghostty_terminal_get(t->raw, 37, &reports);
  if (changed && reports.value) {
    uint8_t buf[16];
    size_t len = 0;
    if (ghostty_color_scheme_report_encode(t->dark, buf, sizeof buf, &len) == 0) answer(t, buf, len);
  }
}

static Term *wrap(void *raw, size_t scrollback) {
  Term *t = calloc(1, sizeof *t);
  if (!t) abort();
  t->raw = raw;
  t->cell_w = 10;
  t->cell_h = 20;
  t->dark = true;
  size_t continuation = 64 * 1024;
  ModeConfig cluster = {2027, true};
  ghostty_terminal_set(raw, 27, &scrollback);
  ghostty_terminal_set(raw, 31, &continuation);
  ghostty_terminal_set(raw, 33, &cluster);
  ghostty_terminal_set(raw, 0, t);
  ghostty_terminal_set(raw, 1, (const void *)on_write);
  ghostty_terminal_set(raw, 4, (const void *)on_version);
  ghostty_terminal_set(raw, 6, (const void *)on_size);
  ghostty_terminal_set(raw, 7, (const void *)on_scheme);
  ghostty_terminal_set(raw, 8, (const void *)on_attributes);
  ghostty_terminal_set(raw, 5, (const void *)on_title);
  dcb_display(t, 0xffffff, 0x282c34, 0xffffff, 0, 0);
  return t;
}

Term *dcb_new(uint16_t cols, uint16_t rows, uint64_t scrollback, const uint8_t *version, size_t len) {
  void *raw = NULL;
  if (ghostty_terminal_new(NULL, &raw, cols ? cols : 1, rows ? rows : 1) != 0) abort();
  Term *t = wrap(raw, scrollback);
  t->version_len = len < sizeof t->version ? len : sizeof t->version;
  memcpy(t->version, version, t->version_len);
  return t;
}

static void drop_made(Term *t) {
  if (t->made) ghostty_free(NULL, t->made, t->made_len);
  t->made = NULL;
  t->made_len = 0;
}

void dcb_free(Term *t) {
  drop_made(t);
  ghostty_terminal_free(t->raw);
  free(t->answers);
  free(t);
}

void dcb_write(Term *t, const uint8_t *data, size_t len) { ghostty_terminal_vt_write(t->raw, data, len); }

int64_t dcb_until_ground(Term *t, const uint8_t *data, size_t len) {
  size_t used = 0;
  return ghostty_terminal_vt_write_until_ground(t->raw, data, len, &used) == 0 ? (int64_t)used : -1;
}

uint64_t dcb_answers(Term *t) { return t->len; }
void dcb_keep(Term *t, uint64_t keep) { if (keep < t->len) t->len = keep; }
void dcb_take(Term *t, uint8_t *out, size_t cap) { memcpy(out, t->answers, cap < t->len ? cap : t->len); t->len = 0; }

bool dcb_title_changed(Term *t) { bool was = t->title_changed; t->title_changed = false; return was; }

uint64_t dcb_get(Term *t, int32_t what) {
  uint16_t small = 0;
  int32_t screen = 0;
  Scrollbar bar = {0};
  switch (what) {
  case 0: ghostty_terminal_get(t->raw, 1, &small); return small;
  case 1: ghostty_terminal_get(t->raw, 2, &small); return small;
  case 2: ghostty_terminal_get(t->raw, 6, &screen); return screen == 1;
  case 3:
    ghostty_terminal_get(t->raw, 2, &small);
    ghostty_terminal_get(t->raw, 9, &bar);
    return bar.total > small ? bar.total - small : 0;
  case 4: return t->cell_w;
  default: return t->cell_h;
  }
}

bool dcb_mode(Term *t, uint16_t mode) {
  ModeConfig cfg = {mode & 0x7fff, false};
  ghostty_terminal_get(t->raw, 37, &cfg);
  return cfg.value;
}

void dcb_resize(Term *t, uint16_t cols, uint16_t rows) {
  ghostty_terminal_resize(t->raw, cols ? cols : 1, rows ? rows : 1, t->cell_w, t->cell_h);
}

static bool ref(Term *t, int32_t tag, uint16_t x, uint32_t y, GridRef *out) {
  Point p = {.tag = tag, .value.coord = {x, y}};
  *out = (GridRef){.size = sizeof *out};
  return ghostty_terminal_grid_ref(t->raw, p, out) == 0;
}

bool dcb_wrapped(Term *t, int32_t tag, uint32_t y) {
  GridRef at;
  uint64_t row = 0;
  bool wrapped = false;
  return ref(t, tag, 0, y, &at) && ghostty_grid_ref_row(&at, &row) == 0 && ghostty_row_get(row, 2, &wrapped) == 0 && wrapped;
}

// what: 0 everything, 1 the screen, 2 history from a row on, 3 the same up to the screen's first cell
// returns the length dcb_copy will hand over, or -1
int64_t dcb_format(Term *t, int32_t emit, int32_t what, uint32_t from, bool extras, bool joined) {
  drop_made(t);
  uint16_t cols = dcb_get(t, 0), rows = dcb_get(t, 1);
  Selection sel = {.size = sizeof sel};
  bool ok = true;
  if (what == 1) ok = ref(t, 0, 0, 0, &sel.start) && ref(t, 0, cols - 1, rows - 1, &sel.end);
  if (what >= 2) ok = ref(t, 3, 0, from, &sel.start);
  if (what == 2) ok = ok && ref(t, 3, cols - 1, dcb_get(t, 3) - 1, &sel.end);
  if (what == 3) ok = ok && ref(t, 0, 0, 0, &sel.end);
  if (!ok) return -1;
  FormatterOptions opts = {
      .size = sizeof opts, .emit = emit, .unwrap = joined, .trim = emit == 0 && joined,
      .extra = {.size = sizeof(TerminalExtra), .modes = extras, .scrolling_region = extras, .tabstops = extras, .pwd = extras,
                .keyboard = extras,
                .screen = {sizeof(ScreenExtra), extras, extras, extras, extras, extras, extras}},
      .selection = what ? &sel : NULL};
  void *f = NULL;
  if (ghostty_formatter_terminal_new(NULL, &f, t->raw, opts) != 0) return 0;
  if (ghostty_formatter_format_alloc(f, NULL, &t->made, &t->made_len) != 0) { t->made = NULL; t->made_len = 0; }
  ghostty_formatter_free(f);
  return t->made_len;
}

int64_t dcb_continuation(Term *t) {
  drop_made(t);
  if (ghostty_terminal_continuation_alloc(t->raw, NULL, &t->made, &t->made_len) != 0) { t->made = NULL; t->made_len = 0; return -1; }
  return t->made ? (int64_t)t->made_len : 0;
}

int64_t dcb_title(Term *t) {
  Str s = {0};
  if (ghostty_terminal_get(t->raw, 12, &s) != 0 || !s.ptr) return 0;
  return s.len;
}
void dcb_title_copy(Term *t, uint8_t *out, size_t cap) {
  Str s = {0};
  if (ghostty_terminal_get(t->raw, 12, &s) == 0 && s.ptr) memcpy(out, s.ptr, cap < s.len ? cap : s.len);
}

void dcb_copy(Term *t, uint8_t *out, size_t cap) {
  if (t->made) memcpy(out, t->made, cap < t->made_len ? cap : t->made_len);
  drop_made(t);
}

// a copy that has left the alternate screen
Term *dcb_primary(Term *t) {
  uint8_t *bytes = NULL;
  size_t len = 0;
  void *d = NULL, *raw = NULL;
  if (ghostty_snapshot_encode_alloc(t->raw, NULL, &bytes, &len) != 0) return NULL;
  if (ghostty_snapshot_decoder_new_buf(NULL, &d, bytes, len) == 0) {
    if (ghostty_snapshot_decoder_decode(d, &raw) != 0) raw = NULL;
    ghostty_snapshot_decoder_free(d);
  }
  ghostty_free(NULL, bytes, len);
  if (!raw) return NULL;
  Term *copy = wrap(raw, SIZE_MAX);
  static const uint8_t leave[] = "\x18\x1b[?1049l";
  dcb_write(copy, leave, sizeof leave - 1);
  return copy;
}

uint64_t dcb_key(Term *t, int32_t key, uint16_t mods, const uint8_t *text, size_t text_len, uint32_t unshifted, uint8_t *out, size_t cap) {
  void *enc = NULL, *ev = NULL;
  if (ghostty_key_encoder_new(NULL, &enc) != 0) return 0;
  if (ghostty_key_event_new(NULL, &ev) != 0) { ghostty_key_encoder_free(enc); return 0; }
  int32_t option_as_alt = 1;
  size_t len = 0;
  ghostty_key_encoder_setopt_from_terminal(enc, t->raw);
  ghostty_key_encoder_setopt(enc, 6, &option_as_alt);
  ghostty_key_event_set_action(ev, 1);
  ghostty_key_event_set_key(ev, key);
  ghostty_key_event_set_mods(ev, mods);
  ghostty_key_event_set_utf8(ev, text, text_len);
  ghostty_key_event_set_unshifted_codepoint(ev, unshifted);
  int32_t rc = ghostty_key_encoder_encode(enc, ev, out, cap, &len);
  ghostty_key_event_free(ev);
  ghostty_key_encoder_free(enc);
  return rc == 0 ? len : 0;
}
