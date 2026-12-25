#!/usr/bin/env bash
# Starts three nodes and the portal. Press Ctrl+C to stop all of them.
cd "$(dirname "$0")" || exit 1
trap 'kill $(jobs -p) 2>/dev/null' EXIT
N=http://127.0.0.1
python3 node.py --demo --name node1 --port 8001 --peers $N:8002,$N:8003 &
python3 node.py --demo --name node2 --port 8002 --peers $N:8001,$N:8003 &
python3 node.py --demo --name node3 --port 8003 --peers $N:8001,$N:8002 &
python3 portal.py --open
