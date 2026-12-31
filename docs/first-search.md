---
type: Tutorial
title: First search
description: Separate a payment call from a comment and find the function that contains it.
tags: [search, tutorial, rust]
---

# First search

Verified `2026-12-31T02:44:43Z` on version `0.1.0`.

A comment and a call both mention a payment. Use [ng](install.md) to tell them apart.
Start with an empty directory outside a Git repository.

## Create the file

Create a Rust file named `shop.rs`. This command overwrites a file of that name.

```sh
cat > shop.rs <<'RUST'
fn checkout() {
    // charge(order) after validation
    charge(order);
}
RUST
```

You don’t need a compiler. The second line describes a call. The third makes it.

## Find the text

Look for the literal text, including the opening parenthesis.

```sh
ng grep -F 'charge(' shop.rs
```

```text
2:    // charge(order) after validation
3:    charge(order);
```

Both lines contain the text. The numbers on the left count from one.

## Find the call

Match a Rust call with one argument. Single quotes keep the shell from expanding `$A`.

```sh
ng ast -l rust -p 'charge($A)' shop.rs
```

```text
shop.rs:3:5: charge(order)
```

The call starts on line 3 at column 5. The pattern matches the expression inside the statement.
The comment drops out.

## Find the function

Ask a question about the directory and keep the first result.

```sh
ng search -k 1 'where do we charge an order' .
```

```text
shop.rs:1-4
1: fn checkout() {
2:     // charge(order) after validation
3:     charge(order);
4: }
```

The heading gives the file and the first and last lines. Read the function to check the answer.
A high rank alone tells you nothing about whether the function runs.

The searches leave the file alone. Remove `shop.rs` to undo the example.
In a Git repository, a search can also start an [index build](indexes.md).
Next, [choose a query](queries.md) for your own code.
