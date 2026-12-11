FROM debian:trixie-slim

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# ---- Base packages and build deps ----
# hadolint ignore=DL3008
RUN export DEBIAN_FRONTEND=noninteractive && \
    apt-get update && apt-get install -y --no-install-recommends \
    bash \
    build-essential \
    ca-certificates \
    curl \
    git \
    gnupg \
    libbz2-dev \
    libffi-dev \
    liblzma-dev \
    libreadline-dev \
    libsqlite3-dev \
    libssl-dev \
    openssh-client \
    pkg-config \
    sudo \
    tar \
    unzip \
    xz-utils \
    zlib1g-dev \
    zsh \
    zsh-syntax-highlighting \
    shellcheck \
    make \
    cmake \
    jq \
    htop \
    less \
    libnotify-bin \
    rsync \
    unar \
    wget \
    tzdata \
    ripgrep \
    fd-find \
    eza \
    python3-minimal \
    locales \
    parallel \
    postgresql-client \
    pulseaudio-utils \
    # Playwright Chromium headless dependencies
    libasound2t64 \
    libnspr4 \
    libnss3 \
    libatk1.0-0t64 \
    libatk-bridge2.0-0t64 \
    libatspi2.0-0t64 \
    libcups2t64 \
    libdrm2 \
    libgbm1 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    xvfb \
    fonts-noto-color-emoji \
    fonts-unifont \
    xfonts-scalable \
    fonts-liberation \
    fonts-ipafont-gothic \
    fonts-wqy-zenhei \
    fonts-tlwg-loma-otf \
    fonts-freefont-ttf \
    # end Playwright Chromium headless dependencies
    && rm -rf /var/lib/apt/lists/*

# Set timezone
# Set timezone and locale
RUN ln -sf /usr/share/zoneinfo/Asia/Tokyo /etc/localtime && \
    sed -i -e 's/# ja_JP.UTF-8 UTF-8/ja_JP.UTF-8 UTF-8/' /etc/locale.gen && locale-gen

# ---- Create unprivileged user ----
RUN useradd --uid 1000 --user-group --create-home --shell /bin/zsh appuser && \
    echo "appuser ALL=(ALL) NOPASSWD:ALL" > /etc/sudoers.d/appuser && \
    chmod 0440 /etc/sudoers.d/appuser

# ---- Configure global shell hook for mise ----
RUN printf '%s\n' \
      "" \
      "if command -v mise >/dev/null 2>&1; then" \
      "  eval \"\$(mise activate zsh)\"" \
      "fi" \
    >> /etc/zsh/zshrc && \
    printf '%s\n' \
      "if command -v mise >/dev/null 2>&1; then" \
      "  eval \"\$(mise activate bash)\"" \
      "fi" \
    > /etc/profile.d/90-mise.sh

# Setup script
RUN mkdir -p /run/filomesa && \
    chown appuser:appuser /run/filomesa && \
    echo 'zsh-newuser-install() { :; }' >> /etc/zsh/zshenv && \
    printf '%s\n' \
      'if [[ -r /run/filomesa/dev-environment ]]; then' \
      '  source /run/filomesa/dev-environment' \
      'fi' \
    >> /etc/zsh/zshenv
COPY setup_dev.sh /config/setup_dev.sh
COPY ssh_config /config/ssh/config
RUN chmod 755 /config/setup_dev.sh

ENV PATH=/home/appuser/.local/share/mise/shims:/home/appuser/.local/bin:$PATH
USER 1000:1000
ENV USER=appuser
ENV HOME=/home/appuser

WORKDIR /repo
