# Build stage: dependencies are resolved in their own layer so source edits
# do not trigger a full re-download.
FROM eclipse-temurin:21-jdk-alpine AS build
WORKDIR /build

COPY .mvn/ .mvn/
COPY mvnw pom.xml ./
RUN chmod +x mvnw && ./mvnw -B dependency:go-offline

COPY src/ src/
RUN ./mvnw -B clean package -DskipTests

# Runtime stage: JRE only, non-root.
FROM eclipse-temurin:21-jre-alpine
WORKDIR /app

RUN addgroup -S alert && adduser -S alert -G alert
COPY --from=build /build/target/alert-service-*.jar app.jar
USER alert

EXPOSE 8081

HEALTHCHECK --interval=30s --timeout=3s --start-period=40s \
    CMD wget -qO- http://localhost:8081/actuator/health || exit 1

ENTRYPOINT ["java", "-XX:MaxRAMPercentage=75", "-jar", "app.jar"]
