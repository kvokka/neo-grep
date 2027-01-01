#!/bin/sh
I=$PWD/029/idx/t3code/ng; T=$PWD/../029/trees/t3code-main
show() { for _ in 1 2 3 4 5; do (cd "$T" || exit; NG_AUTO_INDEX=0 NG_INDEX_DIR=$I "$OLDPWD/bin/spawn" "$1" search -k 10 "session store expiry") ; done | awk '{printf "%.0f ", $3/1024}'; echo "search  $2"
 for _ in 1 2 3 4 5 6 7 8 9; do (cd ~/proj/work/neo-grep/experiments/_data/heldout/juju || exit; "$OLDPWD/bin/spawn" "$1" grep -F 'errors.Capture(err)' domain); done | awk '{printf "%.2f ", $3/1024}'; echo "grep  $2"; }
export NG_INDEX_DIR="$PWD/idx" NG_AUTO_INDEX=0
N=$PWD/ng
show "$N" "as it is"
python3 -c "import os,sys; f=os.open(sys.argv[1],0); os.posix_fadvise(f,0,0,os.POSIX_FADV_DONTNEED)" "$N"; show "$N" "pages of the binary dropped, read by faults"
python3 -c "import os,sys; f=os.open(sys.argv[1],0); os.posix_fadvise(f,0,0,os.POSIX_FADV_DONTNEED)" "$N"; cat "$N" > /dev/null; show "$N" "dropped, read with cat"
cp "$N" /tmp/ng-copy; show /tmp/ng-copy "fresh copy on /tmp"; rm /tmp/ng-copy
for _ in 1 2 3 4 5; do (cd ~/proj/work/neo-grep/experiments/_data/heldout/juju || exit; "$OLDPWD/bin/spawn" -n rg -n -F 'errors.Capture(err)' domain); done | awk '{printf "%.2f ", $3/1024}'; echo "rg"
R=$(command -v rg); python3 -c "import os,sys; f=os.open(sys.argv[1],0); os.posix_fadvise(f,0,0,os.POSIX_FADV_DONTNEED)" "$R"
for _ in 1 2 3 4 5; do (cd ~/proj/work/neo-grep/experiments/_data/heldout/juju || exit; "$OLDPWD/bin/spawn" -n rg -n -F 'errors.Capture(err)' domain); done | awk '{printf "%.2f ", $3/1024}'; echo "rg dropped"; cat "$R" >/dev/null
