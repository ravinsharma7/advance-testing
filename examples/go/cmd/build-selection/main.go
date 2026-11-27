package main

import (
	"fmt"
	"time"

	"github.com/ravinsharma7/advance-testing/examples/go/buildselection"
)

func main() {
	clock := buildselection.NewClock()
	now := clock.Now()
	fmt.Printf("backend=%s elapsed=%s expired=%t\n",
		buildselection.Mode, now, buildselection.Expired(now, time.Second))
}
