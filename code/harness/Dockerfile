FROM us-central1-docker.pkg.dev/publications-516201/cloud-run-source-deploy/s4-base:v1
RUN pip install --no-cache-dir pillow
ENV PYTHONUNBUFFERED=1 TIKTOKEN_CACHE_DIR=/opt/tiktoken PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
COPY sandbox/ /opt/sandbox/build/
# Kanboard (ticketing), patched so forms opened by their address show a Save button
RUN mkdir -p /opt/sandbox && cd /opt/sandbox && \
    TAG=v1.2.58 && \
    echo "kanboard $TAG" >> /opt/sandbox/VERSIONS && \
    curl -sL "https://github.com/kanboard/kanboard/archive/refs/tags/$TAG.tar.gz" | tar xz && mv kanboard-* kanboard && \
    chmod -R a+rw kanboard/data && python3 build/kanboard_patch.py && python3 build/kanboard_seed.py
# Grocy (household stock dashboard, date pickers)
RUN cd /opt/sandbox && curl -sL -o grocy.zip https://github.com/grocy/grocy/releases/download/v4.5.0/grocy_4.5.0.zip && echo 'grocy 4.5.0 (last release before the PHP 8.5 requirement)' >> /opt/sandbox/VERSIONS && mkdir grocy && cd grocy && unzip -q ../grocy.zip && rm ../grocy.zip && \
    (grep -o "\"Version\": *\"[^\"]*\"" version.json || true) | sed 's/^/grocy /' >> /opt/sandbox/VERSIONS && \
    cp config-dist.php data/config.php && \
    sed -i "s/Setting('DISABLE_AUTH', false);/Setting('DISABLE_AUTH', true);/" data/config.php && \
    chmod -R a+rw data && python3 /opt/sandbox/build/grocy_seed.py
# Easy!Appointments (booking widget with a calendar), MariaDB
RUN cd /opt/sandbox && \
    URL=https://github.com/alextselegidis/easyappointments/releases/download/1.6.1/easyappointments-1.6.1.zip && \
    echo "easyappointments $URL" >> /opt/sandbox/VERSIONS && curl -sL -o ea.zip "$URL" && mkdir ea && cd ea && unzip -q ../ea.zip && rm ../ea.zip && \
    (if [ ! -f index.php ]; then d=$(ls -d */ | head -1); mv "$d"* . ; fi) && chmod -R a+rw storage 2>/dev/null; \
    python3 /opt/sandbox/build/ea_seed.py
RUN cat /opt/sandbox/VERSIONS && ls -la /opt/sandbox
WORKDIR /app
COPY models4.py prices4.py s4_agent.py s4_run.py grade4.py treefmt.py wba.py sandboxes.py s4_diag.py pre4.py vendor_cu.py /app/
CMD ["python", "s4_run.py"]
