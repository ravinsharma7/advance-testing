//go:build simulation

package buildselection

import "time"

const Mode = "simulation"

type Clock struct {
	elapsed time.Duration
}

func NewClock() *Clock {
	return &Clock{}
}

func (c *Clock) Now() time.Duration {
	return c.elapsed
}

// Advance is a test-driver control, available only in the simulation build.
// Each Clock owns its own time; tests do not share a package-global clock.
func (c *Clock) Advance(delta time.Duration) {
	next := c.elapsed + delta
	if delta < 0 || next < c.elapsed {
		panic("clock cannot go backward or overflow")
	}
	c.elapsed = next
}
