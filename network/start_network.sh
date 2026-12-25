#!/usr/bin/env bash
# Starts three nodes and the website. Press Ctrl+C to stop all of them.
cd "$(dirname "$0")" || exit 1
trap 'kill $(jobs -p) 2>/dev/null' EXIT
N=http://127.0.0.1
python3 node.py --demo --name node1 --port 8011 --peers $N:8012,$N:8013 &
python3 node.py --demo --name node2 --port 8012 --peers $N:8011,$N:8013 &
python3 node.py --demo --name node3 --port 8013 --peers $N:8011,$N:8012 &
python3 portal.py --open
