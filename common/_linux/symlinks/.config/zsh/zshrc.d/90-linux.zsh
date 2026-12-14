# systemctl --user needs this set over SSH / non-login shells; harmless no-op when a real
# login session already set it via pam_systemd.
export XDG_RUNTIME_DIR="${XDG_RUNTIME_DIR:-/run/user/$(id -u)}"
