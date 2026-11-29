// Invoked by the lineup watch schedule for the current ADL week.
const origin = new URL(process.env.ADL_OFFICE_ORIGIN);
const key = process.env.ADL_OFFICE_CONDITIONAL_RUNNER_KEY;
const siteToken = process.env.ADL_LEAGUE_OFFICE_SITES_SERVICE_TOKEN;
if (origin.protocol !== 'https:' || origin.username || origin.password || origin.pathname !== '/' ||
    origin.search || origin.hash || !key || key.length < 32) {
  throw Error('Configure the HTTPS League Office origin and Conditional Starts runner key.');
}
const headers = {
  Authorization: `Bearer ${key}`,
  ...(siteToken ? { 'OAI-Sites-Authorization': `Bearer ${siteToken}` } : {}),
};
async function office(path, job) {
  const response = await fetch(new URL(path, origin), {
    redirect: 'error', signal: AbortSignal.timeout(60_000),
    ...(job ? { method: 'POST', body: JSON.stringify(job) } : {}),
    headers: job ? { ...headers, 'Content-Type': 'application/json' } : headers,
  });
  if (!response.ok) throw Error(`Conditional Starts service returned HTTP ${response.status}.`);
  return response.json();
}
const { jobs } = await office('/api/conditional-starts-jobs?scheduled=1');      
if (!Array.isArray(jobs) || jobs.length > 32 || jobs.some(job =>
  typeof job.franchise !== 'string' || !/^(?!0000)\d{4}$/.test(job.franchise) ||
| !Number.isInteger(job.week))) {
  throw Error('The Conditional Starts job list could not be verified.');        
}
for (const { franchise, week } of jobs) {
  try {
    const result = await office('/api/conditional-starts-run', { franchise, week
k });
    console.log(franchise, week, result.status);
    if (result.status === 'Needs review') process.exitCode = 1;
  } catch (error) {
    console.error(franchise, week, error.message);
    process.exitCode = 1;
  }
}

