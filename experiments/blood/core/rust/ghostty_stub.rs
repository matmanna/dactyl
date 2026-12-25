//! stands in for ghostty-vt: counts what it is given and answers a few queries. src/screen_stub.blood is its twin

pub struct Terminal {
    pub log: Vec<u8>,
    pub keep: bool,
    pub n: usize,
    responses: Vec<u8>,
    in_apc: bool,
    resize_reports: bool,
}

impl Terminal {
    pub fn stub(keep: bool) -> Self {
        Self { log: vec![], keep, n: 0, responses: vec![], in_apc: false, resize_reports: false }
    }

    pub fn write(&mut self, bytes: &[u8]) {
        self.n += bytes.len();
        if self.keep {
            self.log.extend_from_slice(&(bytes.len() as u32).to_le_bytes());
            self.log.extend_from_slice(bytes);
        }
        if bytes.len() < 2 || bytes[0] != 27 {
            return;
        }
        let last = bytes[bytes.len() - 1];
        match bytes[1] {
            b'[' => {
                if last == b'c' {
                    self.responses.extend_from_slice(b"\x1b[?62;22c");
                } else if last == b'n' {
                    let five = bytes[bytes.len() - 2] == b'5';
                    self.responses.extend_from_slice(if five { b"\x1b[0n" } else { b"\x1b[1;1R" });
                } else if bytes == b"\x1b[?2048h" {
                    self.resize_reports = true;
                    self.responses.extend_from_slice(b"\x1b[48;24;80;480;800t");
                } else if bytes == b"\x1b[?2048l" {
                    self.resize_reports = false;
                }
            }
            b']' => {
                if bytes.len() < 512 && bytes.contains(&b'?') {
                    self.responses.extend_from_slice(b"\x1b]11;rgb:28/2c/34\x07");
                }
            }
            b'_' => self.in_apc = true,
            b'\\' => {
                if self.in_apc {
                    self.responses.extend_from_slice(b"\x1b_Gi=31;EINVAL:no\x1b\\");
                }
                self.in_apc = false;
            }
            _ => {}
        }
    }

    pub fn write_until_ground(&mut self, bytes: &[u8]) -> Option<usize> {
        let n = bytes.iter().position(|b| *b == 7).map(|at| at + 1);
        self.n += n.unwrap_or(bytes.len());
        n
    }

    pub fn paint_with_reflow(&self, history: usize, reflow: bool) -> Vec<u8> {
        format!("{}{}", if reflow { "paint reflowed " } else { "paint " }, self.n + history).into_bytes()
    }

    pub fn take_responses(&mut self) -> Vec<u8> {
        std::mem::take(&mut self.responses)
    }

    pub fn pending_responses(&self) -> usize {
        self.responses.len()
    }

    pub fn replace_response(&mut self, _: usize, _: &[u8], _: &[u8]) {}

    pub fn drop_responses_after(&mut self, keep: usize) {
        self.responses.truncate(keep);
    }

    pub fn dec_mode(&self, mode: u16) -> bool {
        mode == 2048 && self.resize_reports
    }
}
