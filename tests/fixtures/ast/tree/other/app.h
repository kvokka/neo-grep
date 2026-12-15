#pragma once
#ifndef EFFECT_APP_H
#define EFFECT_APP_H
#define SQUARE(x) ((x) * (x))
typedef struct node { struct node *next; int value; } node_t;
/* A C++ header, which ast-grep parses as C. */
namespace effect {
template <typename T> class Pool;
static inline int first(const node_t *n) { return n == NULL ? 0 : n->value; }
}
#endif
