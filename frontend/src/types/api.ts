export interface Health {
  status: string;
  database: string;
  ai: { configured: boolean; model: string };
}

export interface Subject {
  id: number;
  name: string;
  created_at: string;
  updated_at: string;
}
