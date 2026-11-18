export interface ApiMeta {
  page: number;
  page_size: number;
  total: number;
}

export interface ApiResponse<T> {
  data: T;
  meta?: ApiMeta;
}

export interface ApiErrorPayload {
  error: {
    code: string;
    message: string;
    details?: Record<string, unknown>;
    request_id?: string;
  };
}

export interface ListQueryParams {
  page?: number;
  page_size?: number;
  sort?: string;
  status?: string;
  search?: string;
  [key: string]: string | number | boolean | undefined;
}
