#!/bin/bash
# Run on the Linux compute/GNS3 VM Docker daemon that will execute the nodes.
set -euo pipefail
cd "$(dirname "$0")/.."
docker version
docker build -t sdn-lab/controller:0.5 -f images/controller/Dockerfile .
docker build -t sdn-lab/node:0.5 -f images/node/Dockerfile .
docker run --rm --entrypoint /opt/ryu/bin/python sdn-lab/controller:0.5 -c 'from ryu.cmd import manager; print("Ryu image import OK")'
docker run --rm -e PYTHONPATH=/opt/sdn/implementation/controller --entrypoint /opt/ryu/bin/python sdn-lab/controller:0.5 -c 'from m2 import M2; print("M2 image import OK")'
docker run --rm --entrypoint ovs-vsctl sdn-lab/node:0.5 --version
mkdir -p validation
docker image inspect sdn-lab/controller:0.5 sdn-lab/node:0.5 > validation/docker_images_built.json
