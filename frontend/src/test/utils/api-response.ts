export const apiResponse = <T>(data: T) => ({
  data,
  request: new Request("http://test.local"),
  response: new Response(),
});
