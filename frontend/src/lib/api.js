
import axios from "axios";

const BACKEND_URL =
  process.env.REACT_APP_BACKEND_URL ||
  "http://localhost:8000";

export const API = `${BACKEND_URL}/api`;

export const api = axios.create({
  baseURL: API,
  timeout: 60000,
});

export async function getReference() {
  const { data } = await api.get("/estimator/reference");
  return data;
}

export async function calculate(inputs) {
  const { data } = await api.post("/estimator/calculate", inputs);
  return data;
}

export async function calculateFast(inputs) {
  const { data } = await api.post("/estimator/calculate-fast", inputs);
  return data;
}

export async function getInsights(inputs, result) {
  const { data } = await api.post("/estimator/insights", {
    inputs,
    result,
  });
  return data;
}

export async function saveEstimate(inputs, result) {
  const { data } = await api.post("/estimator/save", {
    inputs,
    result,
  });
  return data;
}
export async function getSavedEstimates() {
  const { data } = await api.get("/estimator/list");
  return data;
}

export async function getSavedEstimate(id) {
  const { data } = await api.get(`/estimator/${id}`);
  return data;
}

export async function deleteSavedEstimate(id) {
  const { data } = await api.delete(`/estimator/${id}`);
  return data;
}

export async function lookupLocation(city) {
  const { data } = await api.get("/estimator/location-lookup", {
    params: { city },
  });
  return data;
}
// ===============================
// RATE DATABASE APIs
// ===============================

export async function getRates(params = {}) {
  const { data } = await api.get("/rates", { params });
  return data;
}

