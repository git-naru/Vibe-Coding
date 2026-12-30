# SimulationCraft 공식 이미지(매일 갱신)에 이 앱을 얹는다
FROM simulationcraftorg/simc:latest
RUN apk --no-cache add python3
COPY *.py /app/
COPY data /app/data
COPY static /app/static
ENV SIMC_PATH=/app/SimulationCraft/simc PYTHONUNBUFFERED=1
EXPOSE 8714
ENTRYPOINT ["python3", "/app/server.py", "--host", "0.0.0.0", "--no-browser"]
CMD []
