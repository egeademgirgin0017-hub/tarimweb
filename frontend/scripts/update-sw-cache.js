#!/usr/bin/env node
/**
 * SW cache-bust güncelleyicisi
 * Her build sırasında CACHE_NAME'i timestamp ile günceller
 * Bu sayede deploy'dan sonra tarayıcı yeni assets'i çeker
 */

const fs = require('fs');
const path = require('path');

const swPath = path.join(__dirname, '..', 'static', 'sw.js');
const content = fs.readFileSync(swPath, 'utf8');

// Timestamp ile yeni cache adı oluştur
const newCacheName = `toprak-cache-v${Date.now()}`;

// CACHE_NAME güncelle
const updated = content.replace(
  /CACHE_NAME\s*=\s*'[^']+'/,
  `CACHE_NAME = '${newCacheName}'`
);

fs.writeFileSync(swPath, updated);
console.log(`✅ SW cache güncellendi: ${newCacheName}`);
