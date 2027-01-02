#!/bin/sh
# Gets a folder as a tar file on standard input and returns the PDF on standard output. Messages go to standard error.
#   compile "report.tex" < folder.tar > report.pdf
set -eu
name=${1%.tex}
folder=$(mktemp -d)
trap 'rm -rf "$folder"' EXIT
cd "$folder"
tar -xf -
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-0}" FORCE_SOURCE_DATE=1  # the same source always gives the same file
for round in 1 2 3; do  # contents and references need three rounds
    if ! pdflatex -no-shell-escape -halt-on-error -file-line-error -interaction=nonstopmode "$name.tex" > messages.txt 2>&1 < /dev/null; then
        if grep -q -E '^[^ ]*:[0-9]+: |^!' messages.txt; then
            grep -A 3 -E '^[^ ]*:[0-9]+: |^!' messages.txt | head -n 20 >&2
        else
            tail -n 20 messages.txt >&2
        fi
        exit 1
    fi
done
cat "$name.pdf"
