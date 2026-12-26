FROM python:3.13.3-slim AS dev

# avoid buffering standard output (logs will be shown immediately)
ENV PYTHONUNBUFFERED=1

# copy requirements.txt and and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

#copy application code
COPY . .


FROM --platform=linux/amd64 python:3.13.3-slim AS prd

# avoid buffering standard output (logs will be shown immediately)
ENV PYTHONUNBUFFERED=1

# copy requirements.txt and and install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

#copy application code
COPY . .

# make entrypoint file executable
#RUN chmod +x migrate_quickfs_db_prd.sh

#ENTRYPOINT ["sh", "./migrate_quickfs_db_prd.sh"]

# The end of the command reports how a failed job ended, also if Python was killed and could not write anything:
#   1 = Python error (see the traceback above), 137 = killed, mostly out of memory, 143 = asked to stop (e.g. new deploy)
CMD ["sh", "-c", "python download_eodhd_bulk.py && python main.py --type bulk && python migrate_close_prices.py && python migrate_op_assets_and_liabilities.py && python migrate_fx_rates.py && python migrate_valuation_data.py && python migrate_screener_data.py || { code=$?; echo \"JOB FAILED with exit code $code\"; exit $code; }"]
