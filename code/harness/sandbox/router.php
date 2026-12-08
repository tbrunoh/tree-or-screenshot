<?php
// Router for PHP's built-in server: serve real files, send everything else to index.php.
$root = $_SERVER['DOCUMENT_ROOT'];
$path = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if ($path !== '/' && is_file($root . $path) && substr($path, -4) !== '.php') { return false; }
if (preg_match('#^/index\.php(/.*)?$#', $path, $m)) { $_SERVER['PATH_INFO'] = isset($m[1]) ? $m[1] : '/'; }
$_SERVER['SCRIPT_NAME'] = '/index.php';
$_SERVER['SCRIPT_FILENAME'] = $root . '/index.php';
chdir($root);
require $root . '/index.php';
