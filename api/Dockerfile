# B9 : image de l'API, lecture des vidéos comprise (YOLO-pose). Construite par docker-compose.yml (contexte : la racine).
FROM python:3.12-slim

# opencv, installé par ultralytics, a besoin de ces deux bibliothèques système
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 && rm -rf /var/lib/apt/lists/*
RUN useradd --create-home ayn2 && mkdir /donnees && chown ayn2 /donnees
WORKDIR /app

# torch pour processeur seul (sans CUDA, image bien plus légère), installé avant ultralytics qui le réclame
RUN pip install --no-cache-dir torch==2.11.0 torchvision==0.26.0 --index-url https://download.pytorch.org/whl/cpu
COPY api/requirements.txt api/
RUN pip install --no-cache-dir -r api/requirements.txt ultralytics==8.4.244 lap==0.5.14 imageio==2.38.2 imageio-ffmpeg==0.8.2

# poids de la pose téléchargés à la construction : l'API n'a pas besoin d'Internet pour tourner
RUN python -c "from ultralytics import YOLO; YOLO('yolo26n-pose.pt')" && chown ayn2 /app/yolo26n-pose.pt
COPY src src
COPY api api

USER ayn2
ENV AYN2_DATA=/donnees
EXPOSE 8000
CMD ["uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
