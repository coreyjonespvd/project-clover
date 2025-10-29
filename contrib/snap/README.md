# Luckycoin Snap Packaging

Commands for building and uploading a Luckycoin Core Snap to the Snap Store. Anyone on amd64 (x86_64), arm64 (aarch64), or i386 (i686) should be able to build it themselves with these instructions. This would pull the official Luckycoin binaries from the releases page, verify them, and install them on a user's machine.

## Building Locally
```
sudo apt install snapd
sudo snap install --classic snapcraft
sudo snapcraft
```

### Installing Locally
```
snap install \*.snap --devmode
```

### To Upload to the Snap Store
```
snapcraft login
snapcraft register luckycoin-core
snapcraft upload \*.snap
sudo snap install luckycoin-core
```

### Usage
```
luckycoin-unofficial.cli # for luckycoin-cli
luckycoin-unofficial.d # for luckycoind
luckycoin-unofficial.qt # for luckycoin-qt
luckycoin-unofficial.test # for test_luckycoin
luckycoin-unofficial.tx # for luckycoin-tx
```

### Uninstalling
```
sudo snap remove luckycoin-unofficial
```
