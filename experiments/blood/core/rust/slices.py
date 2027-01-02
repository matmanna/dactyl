"""wire.rs with one change: a DATA frame is copied from the queue's two slices, not byte by byte through drain"""
import sys

OLD = """        let chunk: Vec<u8> = s.pending.drain(..n).collect();
        Some(encode(channel, DATA, &chunk))
"""
NEW = """        let mut frame = Vec::with_capacity(HEADER + n);
        frame.extend_from_slice(&channel.to_le_bytes());
        frame.push(DATA);
        frame.extend_from_slice(&(n as u32).to_le_bytes());
        let (head, tail) = s.pending.as_slices();
        let split = head.len().min(n);
        frame.extend_from_slice(&head[..split]);
        frame.extend_from_slice(&tail[..n - split]);
        drop(s.pending.drain(..n));
        Some(frame)
"""
text = open(sys.argv[1]).read()
assert text.count(OLD) == 1
open(sys.argv[2], "w").write(text.replace(OLD, NEW))
