FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY vgdir ./vgdir
COPY static ./static
ENV PYTHONUNBUFFERED=1
# The database and the ticket key live in /data: mount a volume there.
VOLUME /data
EXPOSE 8080
ENTRYPOINT ["python", "-m", "vgdir"]
CMD ["serve", "--db", "/data/vgdir.sqlite", "--host", "0.0.0.0", "--port", "8080"]
