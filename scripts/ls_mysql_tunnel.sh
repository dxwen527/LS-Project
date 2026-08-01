#!/bin/zsh
set -eu

exec /usr/bin/ssh \
  -o BatchMode=yes \
  -o IdentitiesOnly=yes \
  -o IdentityFile=/Users/1924167890qq.com/.ssh/id_rsa \
  -o ExitOnForwardFailure=yes \
  -o ServerAliveInterval=30 \
  -o ServerAliveCountMax=3 \
  -N \
  -L 3307:127.0.0.1:3306 \
  root@120.25.105.61
