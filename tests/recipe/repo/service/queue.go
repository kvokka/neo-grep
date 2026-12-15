package service

import (
	"context"
	"errors"
	"sync"
)

// ErrClosed is returned after Close.
var ErrClosed = errors.New("queue is closed")

const defaultSize = 64

type Message struct {
	ID   string
	Body []byte
}

type Queue struct {
	mu     sync.Mutex
	items  []Message
	closed bool
}

func NewQueue() *Queue { return &Queue{items: make([]Message, 0, defaultSize)} }

// Push adds a message. It fails when the queue is closed.
func (q *Queue) Push(ctx context.Context, m Message) error {
	q.mu.Lock()
	defer q.mu.Unlock()
	if q.closed {
		return ErrClosed
	}
	q.items = append(q.items, m)
	return ctx.Err()
}

func (q *Queue) Close() { q.closed = true }
