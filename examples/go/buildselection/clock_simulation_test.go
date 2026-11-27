//go:build simulation

package buildselection_test

import (
	"testing"
	"time"

	"github.com/ravinsharma7/advance-testing/examples/go/buildselection"
)

func TestVirtualTimeIsExplicitAndLocal(t *testing.T) {
	first := buildselection.NewClock()
	second := buildselection.NewClock()
	first.Advance(time.Second)
	if !buildselection.Expired(first.Now(), time.Second) {
		t.Fatal("advance did not make the deadline eligible")
	}
	if second.Now() != 0 {
		t.Fatal("one clock changed another simulation's time")
	}
}
