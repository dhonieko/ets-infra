FROM python:3.8.20-slim-bullseye
ENV DEBIAN_FRONTEND=noninteractive EVENTLET_NO_GREENDNS=yes
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 iputils-ping ethtool procps build-essential ca-certificates \
    && python -m venv /opt/ryu
COPY images/controller/requirements-tested.txt /tmp/requirements-tested.txt
RUN /opt/ryu/bin/python -m pip install pip==23.3.2 setuptools==57.5.0 wheel==0.37.1 \
    && /opt/ryu/bin/python -m pip install -r /tmp/requirements-tested.txt \
    && EVENTLET_NO_GREENDNS=yes /opt/ryu/bin/python -c "from ryu.cmd import manager"
COPY implementation /opt/sdn/implementation
COPY images/common /opt/sdn/bin
RUN chmod +x /opt/sdn/bin/*.sh /opt/sdn/bin/*.py
WORKDIR /opt/sdn
CMD ["/opt/sdn/bin/node_console.sh"]
