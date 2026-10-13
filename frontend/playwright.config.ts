import { defineConfig } from '@playwright/test';
export default defineConfig({testDir:'./tests',use:{baseURL:process.env.E2E_URL||'http://localhost:5173',trace:'retain-on-failure'},reporter:'list'});
