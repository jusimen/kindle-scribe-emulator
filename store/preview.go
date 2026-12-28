// Replaces the X11 entry point only in the emulator build.
package main

import (
	"bufio"
	"database/sql"
	_ "embed"
	"fmt"
	"log"
	"os"
	"path/filepath"
)

//go:embed catalog.sql
var fixtureSQL string

// There are no launchable apps in the preview.
func fileExists(string) bool { return false }

// Simulate changes in the displayed catalog. Never dispatch to Backend.run.
func simulate(a *App, op Operation) {
	a.Busy, a.Page, a.Screen = false, 0, "browse"
	a.Message = "Offline preview. No changes were made."
	if op.Action != "install" && op.Action != "uninstall" {
		return
	}
	if p := a.Catalog.Find(op.Argument); p != nil {
		if op.Action == "install" {
			p.Installed = p.Available
			if p.Forge != nil {
				p.Installed = &Version{}
			}
			a.Message = "Installed in this preview only."
		} else {
			p.Installed = nil
			a.Message = "Removed from this preview only."
		}
	}
}

func runPreview() error {
	home, err := os.MkdirTemp("", "store-preview-")
	if err != nil {
		return err
	}
	defer os.RemoveAll(home)
	b := &Backend{Database: filepath.Join(home, "catalog.db"), Home: home, Userstore: home, ABI: "hf"}
	db, err := sql.Open("sqlite", b.Database)
	if err != nil {
		return err
	}
	defer db.Close()
	if _, err := db.Exec(fixtureSQL); err != nil {
		return err
	}
	a := newApp(b)
	if a.Message != "" {
		return fmt.Errorf("initializing preview: %s", a.Message)
	}
	a.Start = func(op Operation) { simulate(a, op) }
	const width, height = 1860, 2480
	gray := make([]byte, width*height)
	scanner := bufio.NewScanner(os.Stdin)
	for scanner.Scan() {
		switch line := scanner.Text(); line {
		case "frame":
		case "back":
			a.key("Escape")
		default:
			var x, y int
			if _, err := fmt.Sscanf(line, "tap %d %d", &x, &y); err != nil {
				return fmt.Errorf("invalid input: %w", err)
			}
			a.tap(x, y)
		}
		if a.Exit {
			_, err := fmt.Println("exit")
			return err
		}
		// The native renderer paints opaque shades of gray, so R = G = B.
		pixels := a.render(width, height).Pix
		for i := range gray {
			gray[i] = pixels[4*i]
		}
		if _, err := fmt.Println("frame"); err != nil {
			return err
		}
		if _, err := os.Stdout.Write(gray); err != nil {
			return err
		}
	}
	return scanner.Err()
}

func main() {
	if err := runPreview(); err != nil {
		log.Fatal(err)
	}
}
