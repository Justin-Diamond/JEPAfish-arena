// Arena host for the upstream TinyPawn UCI front end. MIT, see ../LICENSE.txt.
#include <stdlib.h>
#include <string.h>
#include "uci.h"

static unsigned char *weights;
static char input[16384], response[512];
static uci_t player;

void pawn_yield(void) {}

static void read_weights(uint32_t offset, void *dest, uint32_t size) {
    if (offset > pawn_blob_size() || size > pawn_blob_size() - offset) __builtin_trap();
    memcpy(dest, weights + offset, size);
}

static void append(const char *line) {
    if (strlen(response) + strlen(line) + 2 > sizeof response) __builtin_trap();
    strcat(response, line);
    strcat(response, "\n");
}

__attribute__((import_module("arena"), import_name("milliseconds")))
extern uint32_t milliseconds(void);

void *reserve_weights(uint32_t size) {
    if (weights || size != pawn_blob_size()) return NULL;
    return weights = malloc(size);
}

char *start(void) {
    if (!weights || !uci_blob_ok(read_weights)) return NULL;
    player.ws = pawn_ws_new();
    if (!player.ws) return NULL;
    player.rd = read_weights;
    player.ms = milliseconds;
    player.out = append;
    player.ok = 1;
    uci_init(&player);
    return input;
}

char *command(uint32_t opening_seed) {
    response[0] = 0;
    player.opening_seed = opening_seed;
    uci_command(&player, input);
    return response;
}
