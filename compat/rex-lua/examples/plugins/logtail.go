// a log tail with a filter. options: {"file": "/path/to.log"}. without a file it makes up demo lines.
// build it once, beside this file: go build -o logtail logtail.go
package main

import (
	"bufio"
	"encoding/json"
	"fmt"
	"io"
	"os"
	"os/exec"
	"strconv"
	"strings"
	"time"
)

const keep = 2000

func stty(args ...string) string {
	cmd := exec.Command("stty", args...)
	cmd.Stdin = os.Stdin
	out, _ := cmd.Output()
	return strings.TrimSpace(string(out))
}

func follow(path string, lines chan<- string) {
	f, err := os.Open(path)
	if err != nil {
		lines <- "cannot read the log: " + err.Error()
		return
	}
	defer f.Close()
	if st, err := f.Stat(); err == nil && st.Size() > 64<<10 {
		f.Seek(-64<<10, io.SeekEnd)
	}
	r, part := bufio.NewReader(f), ""
	for {
		text, err := r.ReadString('\n')
		part += text
		if err == nil {
			lines <- strings.TrimRight(part, "\r\n")
			part = ""
			continue
		}
		time.Sleep(250 * time.Millisecond)
	}
}

func demo(lines chan<- string) {
	what := []string{"INFO  request served in 12 ms", "INFO  cache warmed", "WARN  slow query, 840 ms",
		"INFO  job finished", "ERROR payment service timed out", "INFO  request served in 9 ms"}
	for i := 0; ; i++ {
		lines <- "demo " + strconv.Itoa(i+1) + "  " + what[i%len(what)]
		if i > 10 {
			time.Sleep(time.Second)
		}
	}
}

func size() (rows, cols int) {
	rows, cols = 24, 80
	fmt.Sscan(stty("size"), &rows, &cols)
	return
}

func clip(s string, n int) string {
	out := []rune{}
	for _, r := range s {
		if r < 32 || r == 127 || (r >= 128 && r < 160) {
			r = ' '
		}
		if len(out) < n {
			out = append(out, r)
		}
	}
	return string(out)
}

func main() {
	var options struct {
		File string `json:"file"`
	}
	json.Unmarshal([]byte(os.Getenv("DACTYL_BLOCK_OPTIONS")), &options)

	old := stty("-g")
	stty("-icanon", "-echo", "min", "1")
	defer func() {
		stty(old)
		fmt.Print("\x1b[?25h")
	}()
	fmt.Print("\x1b[?25l\x1b[2J")

	lines, keys := make(chan string, 256), make(chan byte)
	if options.File != "" {
		go follow(options.File, lines)
	} else {
		go demo(lines)
	}
	go func() {
		one := make([]byte, 1)
		for {
			if _, err := os.Stdin.Read(one); err != nil {
				close(keys)
				return
			}
			keys <- one[0]
		}
	}()

	all, filter, typing := []string{}, "", false
	tick := time.NewTicker(200 * time.Millisecond)
	dirty := true
	for {
		select {
		case line := <-lines:
			all = append(all, line)
			if len(all) > keep {
				all = all[len(all)-keep:]
			}
			dirty = true
		case key, ok := <-keys:
			switch {
			case !ok || (!typing && key == 'q'):
				return
			case !typing && key == '/':
				typing, filter = true, ""
			case typing && (key == '\r' || key == '\n'):
				typing = false
			case key == 27:
				typing, filter = false, ""
			case typing && (key == 127 || key == 8):
				if filter != "" {
					filter = filter[:len(filter)-1]
				}
			case typing && key >= 32 && key < 127:
				filter += string(rune(key))
			}
			dirty = true
		case <-tick.C:
			if !dirty {
				continue
			}
			dirty = false
			rows, cols := size()
			shown := []string{}
			for i := len(all) - 1; i >= 0 && len(shown) < rows-2; i-- {
				if strings.Contains(strings.ToLower(all[i]), strings.ToLower(filter)) {
					shown = append(shown, all[i])
				}
			}
			screen := "\x1b[H"
			for i := rows - 3; i >= 0; i-- {
				if i < len(shown) {
					screen += clip(shown[i], cols)
				}
				screen += "\x1b[K\r\n"
			}
			status := "/ filter   q quit"
			if typing {
				status = "filter: " + filter + "_"
			} else if filter != "" {
				status = "filter: " + filter + "   esc clear   q quit"
			}
			fmt.Print(screen + "\r\n\x1b[2m" + clip(status, cols) + "\x1b[0m\x1b[J")
		}
	}
}
