<?php

declare(strict_types=1);

function loadEnv(string $filePath): array
{
    if (!is_file($filePath)) {
        return [];
    }

    $values = [];
    $lines = file($filePath, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
    if ($lines === false) {
        return [];
    }

    foreach ($lines as $line) {
        $trimmed = trim($line);
        if ($trimmed === '' || str_starts_with($trimmed, '#')) {
            continue;
        }

        $parts = explode('=', $trimmed, 2);
        $key = trim($parts[0]);
        $value = isset($parts[1]) ? trim($parts[1]) : '';
        $values[$key] = $value;
    }

    return $values;
}

function parseJsonObject(string $json, string $fieldName): array
{
    if (trim($json) === '') {
        return [];
    }

    $decoded = json_decode($json, true);
    if (!is_array($decoded)) {
        throw new RuntimeException("Le champ {$fieldName} doit contenir un objet JSON valide.");
    }

    return $decoded;
}

function normalizePath(string $path): string
{
    $trimmed = trim($path);
    if ($trimmed === '') {
        return '/';
    }

    return str_starts_with($trimmed, '/') ? $trimmed : '/' . $trimmed;
}

$env = loadEnv(__DIR__ . '/.env');
$apiBaseUrl = $env['VALO_API_BASE_URL'] ?? 'https://api.henrikdev.xyz';
$apiKey = $env['VALO_API_KEY'] ?? '';
$apiKeyHeader = $env['VALO_API_KEY_HEADER'] ?? 'Authorization';

$form = [
    'method' => 'GET',
    'path' => '/valorant/v1/status/eu',
    'query' => '{}',
    'headers' => '{}',
    'body' => '',
];

$result = null;
$errorMessage = null;

if ($_SERVER['REQUEST_METHOD'] === 'POST') {
    $form['method'] = strtoupper(trim((string) ($_POST['method'] ?? 'GET')));
    $form['path'] = (string) ($_POST['path'] ?? '');
    $form['query'] = (string) ($_POST['query'] ?? '{}');
    $form['headers'] = (string) ($_POST['headers'] ?? '{}');
    $form['body'] = (string) ($_POST['body'] ?? '');

    try {
        $routePath = normalizePath($form['path']);
        $queryParams = parseJsonObject($form['query'], 'query');
        $customHeaders = parseJsonObject($form['headers'], 'headers');

        $baseParts = parse_url($apiBaseUrl);
        if (!is_array($baseParts) || empty($baseParts['scheme']) || empty($baseParts['host'])) {
            throw new RuntimeException('VALO_API_BASE_URL est invalide.');
        }

        $url = rtrim($apiBaseUrl, '/') . $routePath;
        if ($queryParams !== []) {
            $url .= '?' . http_build_query($queryParams);
        }

        $targetParts = parse_url($url);
        if (!is_array($targetParts) || ($targetParts['host'] ?? '') !== $baseParts['host']) {
            throw new RuntimeException("Le chemin demande sort de l'API configuree.");
        }

        $curl = curl_init($url);
        if ($curl === false) {
            throw new RuntimeException("Impossible d'initialiser cURL.");
        }

        $requestHeaders = ['Accept: application/json'];
        if ($apiKey !== '') {
            $requestHeaders[] = $apiKeyHeader . ': ' . $apiKey;
        }

        foreach ($customHeaders as $headerName => $headerValue) {
            if (!is_scalar($headerValue)) {
                throw new RuntimeException('Les valeurs de headers doivent etre simples.');
            }

            $requestHeaders[] = $headerName . ': ' . (string) $headerValue;
        }

        curl_setopt_array($curl, [
            CURLOPT_RETURNTRANSFER => true,
            CURLOPT_CUSTOMREQUEST => $form['method'],
            CURLOPT_HTTPHEADER => $requestHeaders,
            CURLOPT_HEADER => true,
            CURLOPT_TIMEOUT => 30,
        ]);

        if (!in_array($form['method'], ['GET', 'HEAD'], true) && trim($form['body']) !== '') {
            $requestBody = $form['body'];
            $requestHeaders[] = 'Content-Type: application/json';
            curl_setopt($curl, CURLOPT_HTTPHEADER, $requestHeaders);
            curl_setopt($curl, CURLOPT_POSTFIELDS, $requestBody);
        }

        $rawResponse = curl_exec($curl);
        if ($rawResponse === false) {
            $curlError = curl_error($curl);
            curl_close($curl);
            throw new RuntimeException('Erreur cURL: ' . $curlError);
        }

        $statusCode = curl_getinfo($curl, CURLINFO_RESPONSE_CODE);
        $headerSize = curl_getinfo($curl, CURLINFO_HEADER_SIZE);
        $responseHeadersRaw = substr($rawResponse, 0, $headerSize);
        $responseBodyRaw = substr($rawResponse, $headerSize);
        curl_close($curl);

        $decodedBody = json_decode($responseBodyRaw, true);
        $result = [
            'url' => $url,
            'status' => $statusCode,
            'headers' => trim($responseHeadersRaw),
            'body' => json_last_error() === JSON_ERROR_NONE ? $decodedBody : $responseBodyRaw,
        ];
    } catch (Throwable $exception) {
        $errorMessage = $exception->getMessage();
    }
}
?>
<!DOCTYPE html>
<html lang="fr">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>ValoCustomStats</title>
    <style>
        :root {
            --bg: #f6f2ec;
            --panel: #ffffff;
            --border: #dbcfc2;
            --text: #241b14;
            --muted: #6d5b4c;
            --accent: #b6422e;
        }

        * {
            box-sizing: border-box;
        }

        body {
            margin: 0;
            font-family: Georgia, "Times New Roman", serif;
            color: var(--text);
            background: linear-gradient(180deg, #f7f1e8 0%, #efe4d6 100%);
        }

        .page {
            width: min(1000px, calc(100% - 24px));
            margin: 0 auto;
            padding: 32px 0 40px;
        }

        .panel {
            background: var(--panel);
            border: 1px solid var(--border);
            border-radius: 18px;
            padding: 20px;
            margin-top: 18px;
        }

        h1, h2 {
            margin-top: 0;
        }

        p {
            color: var(--muted);
            line-height: 1.5;
        }

        .grid {
            display: grid;
            grid-template-columns: 180px 1fr;
            gap: 14px;
        }

        label {
            display: block;
            margin-bottom: 14px;
            font-weight: 700;
        }

        input, select, textarea, button {
            width: 100%;
            margin-top: 8px;
            padding: 12px 14px;
            border-radius: 12px;
            border: 1px solid var(--border);
            font: inherit;
        }

        textarea {
            min-height: 110px;
            resize: vertical;
        }

        button {
            width: auto;
            min-width: 180px;
            background: var(--accent);
            color: #fff;
            border: none;
            cursor: pointer;
            font-weight: 700;
        }

        pre {
            white-space: pre-wrap;
            word-break: break-word;
            background: #201913;
            color: #f6eadf;
            padding: 16px;
            border-radius: 14px;
            overflow: auto;
        }

        .meta {
            font-size: 0.95rem;
        }

        .error {
            color: #8a1f16;
            font-weight: 700;
        }

        @media (max-width: 720px) {
            .grid {
                grid-template-columns: 1fr;
            }
        }
    </style>
</head>
<body>
    <main class="page">
        <section class="panel">
            <h1>ValoCustomStats</h1>
            <p>Page PHP minimale pour tester des appels personnalises a une API Valorant depuis un site LAMP autoberge.</p>
            <p class="meta">
                API de base: <strong><?= htmlspecialchars($apiBaseUrl, ENT_QUOTES, 'UTF-8') ?></strong><br>
                Cle API configuree: <strong><?= $apiKey !== '' ? 'oui' : 'non' ?></strong><br>
                Header de cle: <strong><?= htmlspecialchars($apiKeyHeader, ENT_QUOTES, 'UTF-8') ?></strong>
            </p>
        </section>

        <section class="panel">
            <h2>Test d'appel API</h2>
            <form method="post">
                <div class="grid">
                    <label>
                        Methode
                        <select name="method">
                            <?php foreach (['GET', 'POST', 'PUT', 'PATCH', 'DELETE'] as $method): ?>
                                <option value="<?= $method ?>" <?= $form['method'] === $method ? 'selected' : '' ?>><?= $method ?></option>
                            <?php endforeach; ?>
                        </select>
                    </label>

                    <label>
                        Endpoint
                        <input type="text" name="path" value="<?= htmlspecialchars($form['path'], ENT_QUOTES, 'UTF-8') ?>" required>
                    </label>
                </div>

                <label>
                    Query params JSON
                    <textarea name="query"><?= htmlspecialchars($form['query'], ENT_QUOTES, 'UTF-8') ?></textarea>
                </label>

                <label>
                    Headers supplementaires JSON
                    <textarea name="headers"><?= htmlspecialchars($form['headers'], ENT_QUOTES, 'UTF-8') ?></textarea>
                </label>

                <label>
                    Body brut ou JSON
                    <textarea name="body"><?= htmlspecialchars($form['body'], ENT_QUOTES, 'UTF-8') ?></textarea>
                </label>

                <button type="submit">Envoyer la requete</button>
            </form>
        </section>

        <section class="panel">
            <h2>Resultat</h2>
            <?php if ($errorMessage !== null): ?>
                <p class="error"><?= htmlspecialchars($errorMessage, ENT_QUOTES, 'UTF-8') ?></p>
            <?php elseif ($result !== null): ?>
                <p><strong>URL:</strong> <?= htmlspecialchars((string) $result['url'], ENT_QUOTES, 'UTF-8') ?></p>
                <p><strong>Status:</strong> <?= htmlspecialchars((string) $result['status'], ENT_QUOTES, 'UTF-8') ?></p>
                <h3>Headers</h3>
                <pre><?= htmlspecialchars((string) $result['headers'], ENT_QUOTES, 'UTF-8') ?></pre>
                <h3>Body</h3>
                <pre><?= htmlspecialchars(json_encode($result['body'], JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES) ?: (string) $result['body'], ENT_QUOTES, 'UTF-8') ?></pre>
            <?php else: ?>
                <p>Aucun appel envoye pour le moment.</p>
            <?php endif; ?>
        </section>
    </main>
</body>
</html>
