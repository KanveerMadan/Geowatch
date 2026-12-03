#!/bin/bash
# R43 (compute only), on a Linux x86-64 VM: run the frozen SFINCS inputs with the pinned image. No credentials, no labels.
#   ./cloud_vm_run.sh setup | calib | all <threads> <noavx 0|1> <parallel>
set -u; cd "$(dirname "$0")"; IMG=deltares/sfincs-cpu@sha256:cab764e13a6cbac11fff6a6116201bfab3eef33fd9f0892e47a4cacac14b3bf2
one() { # run-name threads noavx outdir
  local n=$1 t=$2 x=$3 o=$4 d; [ -f "$o/$n.npz" ] && return 0; d=$(mktemp -d /tmp/sf.XXXXXX); cp inputs/$n/sfincs.* "$d/"
  local e=(-e OMP_NUM_THREADS=$t); [ "$x" = 1 ] && e+=(-e GLIBC_TUNABLES=glibc.cpu.hwcaps=-AVX_Usable,-AVX2_Usable,-FMA_Usable,-FMA4_Usable,-AVX,-AVX2,-FMA,-FMA4)
  timeout 4h docker run --rm "${e[@]}" --memory 3g -v "$d:/data" --entrypoint sfincs $IMG > "$d/log.txt" 2>&1; local rc=$?
  python3 -I extract.py "$d" "$n" "$rc" "$o" || echo "FAILED $n rc=$rc" >> failed.txt; rm -rf "$d"; }
export -f one; export IMG
case $1 in
 setup) apt-get update -qq && apt-get install -y -qq docker.io python3-h5py python3-numpy >/dev/null && docker pull -q $IMG && nproc && lscpu | grep 'Model name';;
 calib) for n in $(cat check_runs.txt); do for c in "8 1" "8 0" "1 1" "1 0"; do set -- $c; mkdir -p calib/t$1_x$2; echo "$n $1 $2 calib/t$1_x$2"; done; done | xargs -P 4 -L1 bash -c 'one $0 $1 $2 $3'; find calib -name '*.npz' | wc -l;;
 all) mkdir -p out; ls inputs | xargs -P $4 -I{} bash -c "one {} $2 $3 out"; ls out/*.npz | wc -l; cat failed.txt 2>/dev/null;;
esac
