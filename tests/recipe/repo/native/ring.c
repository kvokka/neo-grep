#include <stdlib.h>
#include "ring.h"

#define RING_SIZE 128

struct ring {
    int head;
    int tail;
    int data[RING_SIZE];
};

typedef struct ring ring_t;

/* Adds a value, or fails when the ring is full. */
static int
ring_push(struct ring *r, int value)
{
    int next = (r->head + 1) % RING_SIZE;
    if (next == r->tail)
        return -1;
    r->data[r->head] = value;
    r->head = next;
    return 0;
}

int ring_pop(ring_t *r, int *value);
