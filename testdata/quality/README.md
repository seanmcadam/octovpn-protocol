# Path quality vectors

Language-neutral vectors for path quality bands in
[`spec/octovpn-wire-v1.md`](../../spec/octovpn-wire-v1.md#88-path-quality).

`samples` is a sequence of completed pings: `0` received, `1` lost. The
checker keeps the last 1000 samples. `completed` and `lost` may be given
directly when the window contents do not matter.

## Running

```bash
python3 tools/check_quality.py
```
