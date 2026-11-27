package buildselection_test

import (
	"testing"
	"time"

	"github.com/ravinsharma7/advance-testing/examples/go/buildselection"
)

func TestDeadlineBoundary(t *testing.T) {
	deadline := time.Second
	if buildselection.Expired(deadline-time.Nanosecond, deadline) {
		t.Fatal("expired before deadline")
	}
	if !buildselection.Expired(deadline, deadline) {
		t.Fatal("did not expire at deadline")
	}
	if !buildselection.Expired(deadline+time.Nanosecond, deadline) {
		t.Fatal("did not expire after deadline")
	}
}
