# LaTeX for the report. Ubuntu 24.04 contains the same version (TeX Live 2023, pdfTeX 1.40.25) that made the approved
# GDEV report v3, so the layout stays the same down to the line. Tectonic was tested too: it gives 31 pages instead of 30.
FROM ubuntu:24.04
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        texlive-latex-base texlive-latex-recommended texlive-latex-extra texlive-pictures texlive-fonts-recommended lmodern \
    && rm -rf /var/lib/apt/lists/*
COPY compile.sh /usr/local/bin/compile
RUN chmod 755 /usr/local/bin/compile && useradd --create-home writer
USER writer
ENTRYPOINT ["compile"]
