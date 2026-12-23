FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive
RUN printf '#!/bin/sh\nexit 101\n' > /usr/sbin/policy-rc.d && chmod +x /usr/sbin/policy-rc.d \
    && apt-get update && apt-get install -y --no-install-recommends openvswitch-switch python3 iproute2 iputils-ping iperf3 tcpdump ethtool procps ca-certificates
COPY implementation /opt/sdn/implementation
COPY images/common /opt/sdn/bin
RUN chmod +x /opt/sdn/bin/*.sh /opt/sdn/bin/*.py
WORKDIR /opt/sdn
CMD ["/opt/sdn/bin/node_console.sh"]
