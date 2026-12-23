FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app app
COPY static static
COPY data/ data/
RUN mkdir -p /app/persist && useradd -m twiggy && chown -R twiggy:twiggy /app
USER root
COPY docker-entrypoint.py /usr/local/bin/twiggy-entrypoint.py
ENTRYPOINT ["python","-I","/usr/local/bin/twiggy-entrypoint.py"]
ENV TWIGGY_DB=/app/persist/twiggy.db
EXPOSE 8000
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8000"]
