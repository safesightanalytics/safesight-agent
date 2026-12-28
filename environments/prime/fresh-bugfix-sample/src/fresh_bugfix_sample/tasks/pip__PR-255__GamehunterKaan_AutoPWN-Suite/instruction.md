# Bug Fix Task: Wait longer for devices that answer host discovery slowly

- **Repository:** `GamehunterKaan/AutoPWN-Suite` (python)
- **Affected area:** `autopwn_suite`

### Reported issue

**Host discovery misses Wi-Fi devices that answer slowly**

Host discovery misses devices that are online, and how many it finds changes from run to run. On a home network with many Wi-Fi devices, the same scan found nearly all of them in one run and only a few in the next, seconds later.

**To reproduce:** as root, run discovery on a local network with Wi-Fi devices several times (`sudo autopwn-suite -t <network>/24 -st arp`) and compare the lists of hosts.

**Cause:** discovery runs `nmap -sn -PR` with Nmap's default timing. The router answers within about a millisecond, so Nmap lowers how long it waits for every other address to its minimum of 100 ms. A Wi-Fi device in power saving often takes longer, and its answer comes too late.

It is not specific to a version: the published 2.13.0 image (Nmap 7.95), an image with Nmap 7.992 and Nmap 7.95 without a container all behave this way.

**Possible fix:** wait at least 500 ms for an answer during discovery (`--min-rtt-timeout 500ms`). In a first test this found nearly all devices in most runs and took about 8 seconds instead of 3 for a /24 network.

## Instructions
Fix the bug in `GamehunterKaan/AutoPWN-Suite` starting from the checked-out base commit. Make only the minimal source changes needed to resolve the issue, and ensure both the regression tests for this bug and the existing test suite pass.

## Instructions

- The repository `GamehunterKaan/AutoPWN-Suite` is checked out at the base commit `1f99fc02ddc67677db04a85efcdd1958164dd039` in `/repo`.
- Edit the source code in `/repo` so the issue above is fixed.
- Do not modify test files. The grader restores test files and then applies its own tests, so edits to tests do not help.
- Your changes are graded automatically after you finish. Leave your edits in the working tree; you do not need to commit.
- There is no network access.
