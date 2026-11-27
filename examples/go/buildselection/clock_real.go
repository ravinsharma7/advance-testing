//go:build !simulation

package buildselection

import "time"

const Mode = "production"

type Clock struct {
	started time.Time
}

func NewClock() *Clock {
	return &Clock{started: time.Now()}
}

func (c *Clock) Now() time.Duration {
	return time.Since(c.started)
}
