// Package buildselection demonstrates compile-time backend selection. Replacing
// a clock alone does not control goroutine scheduling or establish full DST.
package buildselection

import "time"

// Expired is the identical decision function in both builds.
func Expired(now, deadline time.Duration) bool {
	return now >= deadline
}
