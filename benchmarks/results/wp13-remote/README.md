# WP13 remote fetch evidence

| Field | Value |
|-------|--------|
| Remote ref | `goal/wp13-remote-fetch` @ `0475035` |
| Index | https://raw.githubusercontent.com/iamthamanic/motion-lib/goal/wp13-remote-fetch/library/index.json |
| PR | https://github.com/iamthamanic/motion-lib/pull/19 |
| Motion IDs | `c013abad0001` (new v1.0), `00000000000a` (main baseline) |
| Checksum | **OK** — see `remote_fetch_proof.json` |
| Transport | HTTP raw only (`local_mirror: false`) |

Reproduce:

```bash
python scripts/wp13_remote_proof.py --ref goal/wp13-remote-fetch --also-main-baseline
motionlib catalog fetch c013abad0001 --dest /tmp/cache --ref goal/wp13-remote-fetch
```