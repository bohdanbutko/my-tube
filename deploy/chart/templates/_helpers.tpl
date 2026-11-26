{{/* The name of a workload: the HTTP one is the service itself, another one is `<service>-<workload>`. */}}
{{- define "service.workloadName" -}}
{{- if eq .name "http" }}{{ .root.Values.service }}{{ else }}{{ .root.Values.service }}-{{ .name }}{{ end -}}
{{- end }}

{{- define "service.image" -}}
{{ .Values.image.repository }}:{{ .Values.image.tag }}
{{- end }}

{{/* The environment of a container: the Secrets, the ConfigMap, and the name of the process for the traces. */}}
{{- define "service.environment" -}}
envFrom:
  - configMapRef:
      name: {{ .fullname }}
{{- range .root.Values.secrets }}
  - secretRef:
      name: {{ . }}
{{- end }}
env:
  - name: OTEL_SERVICE_NAME
    value: {{ .fullname }}
  {{- if .workload.kafka }}
  # the user of the workload in Kafka (a KafkaUser of its own, with the ACLs of its `kafka` values): `common` logs in with it
  - name: KAFKA_SASL_PASSWORD
    valueFrom:
      secretKeyRef:
        name: {{ .fullname }}
        key: password
  {{- end }}
{{- end }}

{{- define "service.volumes" -}}
{{- if .Values.secretFiles }}
volumes:
{{- range $index, $file := .Values.secretFiles }}
  - name: file-{{ $index }}
    secret:
      secretName: {{ $file.secret }}
{{- end }}
{{- end }}
{{- end }}

{{- define "service.volumeMounts" -}}
{{- if .Values.secretFiles }}
volumeMounts:
{{- range $index, $file := .Values.secretFiles }}
  - name: file-{{ $index }}
    mountPath: {{ $file.path }}
    subPath: {{ $file.key }}
    readOnly: true
{{- end }}
{{- end }}
{{- end }}
