FROM gradle:8.14.3-jdk21
USER root
RUN apt-get update && apt-get install -y --no-install-recommends python3 git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
ENV GRADLE_USER_HOME=/home/gradle/.gradle
WORKDIR /workspace
USER gradle
CMD ["bash"]
