#!/bin/bash
# Compila el solver que usa irace: genera solver
# Recompilar cada vez que se cambie emtsp_irace.cpp o se cambie de máquina.
set -e
cd "$(dirname "$0")"

CXX="${CXX:-clang++}"
command -v "$CXX" >/dev/null 2>&1 || CXX=g++

"$CXX" -std=c++17 -O2 -o solver emtsp_irace.cpp
echo "OK: solver ($("$CXX" --version | head -n1))"
