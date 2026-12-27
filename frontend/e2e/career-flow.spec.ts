import { expect, test } from '@playwright/test'

function createResumePdf(): Buffer {
  const stream =
    'BT /F1 12 Tf 72 720 Td (Maya Rivera) Tj ' +
    '0 -20 Td (maya@example.com) Tj ' +
    '0 -20 Td (Python developer) Tj ' +
    '0 -20 Td (Senior Software Engineer at Acme Labs) Tj ' +
    '0 -20 Td (Built Python APIs for customer accounts.) Tj ' +
    '0 -20 Td (Python) Tj ' +
    '0 -20 Td (2020 - 2024) Tj ET'
  const objects = [
    '<< /Type /Catalog /Pages 2 0 R >>',
    '<< /Type /Pages /Kids [3 0 R] /Count 1 >>',
    '<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources ' +
      '<< /Font << /F1 4 0 R >> >> /Contents 5 0 R >>',
    '<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>',
    `<< /Length ${Buffer.byteLength(stream, 'ascii')} >>\nstream\n${stream}\nendstream`,
  ]
  let pdf = '%PDF-1.4\n'
  const offsets = [0]
  for (const [index, object] of objects.entries()) {
    offsets.push(Buffer.byteLength(pdf, 'ascii'))
    pdf += `${index + 1} 0 obj\n${object}\nendobj\n`
  }
  const xrefOffset = Buffer.byteLength(pdf, 'ascii')
  pdf += `xref\n0 ${objects.length + 1}\n0000000000 65535 f \n`
  for (const offset of offsets.slice(1)) {
    pdf += `${String(offset).padStart(10, '0')} 00000 n \n`
  }
  pdf += `trailer\n<< /Size ${objects.length + 1} /Root 1 0 R >>\n`
  pdf += `startxref\n${xrefOffset}\n%%EOF\n`
  return Buffer.from(pdf, 'ascii')
}

test('register, upload, analyze, match, generate, and delete a resume', async ({
  page,
  request,
}) => {
  test.skip(
    !process.env.TEST_DATABASE_URL,
    'Set TEST_DATABASE_URL to an isolated PostgreSQL *_test database.',
  )

  const email = `maya-${Date.now()}@example.test`
  const password = 'TestPassphrase-123!'
  const registration = page.waitForResponse(
    (response) =>
      response.url().endsWith('/api/v1/auth/register') &&
      response.request().method() === 'POST',
  )

  await page.goto('/register')
  await page.getByLabel('Email address').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Create account' }).click()

  const registrationResponse = await registration
  expect(registrationResponse.status()).toBe(201)
  const auth = (await registrationResponse.json()) as {
    access_token: string
    user: { email: string }
  }
  expect(auth.user.email).toBe(email)
  await expect(page.getByRole('heading', { name: /Your next move/ })).toBeVisible()

  await page.goto('/app/resumes')
  await page.getByLabel('Resume file').setInputFiles({
    name: 'Maya-Rivera.pdf',
    mimeType: 'application/pdf',
    buffer: createResumePdf(),
  })
  await page.getByRole('button', { name: 'Upload resume' }).click()
  await expect(page.getByRole('heading', { name: 'Maya-Rivera.pdf' })).toBeVisible()
  await page.getByRole('button', { name: 'View Maya-Rivera.pdf' }).click()
  await expect(page.getByText(/Built Python APIs for customer accounts/)).toBeVisible()
  const resumeResponse = await request.get('/api/v1/resumes', {
    headers: { Authorization: `Bearer ${auth.access_token}` },
  })
  expect(resumeResponse.ok()).toBeTruthy()
  const resumes = (await resumeResponse.json()) as Array<{ id: string; filename: string }>
  const resume = resumes.find((item) => item.filename === 'Maya-Rivera.pdf')
  expect(resume).toBeDefined()

  const headers = { Authorization: `Bearer ${auth.access_token}` }
  const jobResponse = await request.post('/api/v1/job-descriptions', {
    headers,
    data: {
      title: 'Senior Python Engineer',
      company: 'Acme Labs',
      raw_text:
        'Required: Python. Preferred: Docker. Senior engineer to build Python APIs.',
    },
  })
  expect(jobResponse.status()).toBe(201)
  const job = (await jobResponse.json()) as { id: string }

  const analysisResponse = await request.post(
    `/api/v1/resumes/${resume!.id}/analyses`,
    { headers },
  )
  expect(analysisResponse.status()).toBe(202)
  const analysisCreated = (await analysisResponse.json()) as { id: string }
  const analysisResponseDone = await request.get(
    `/api/v1/analyses/${analysisCreated.id}`,
    { headers },
  )
  expect(analysisResponseDone.status()).toBe(200)
  const analysis = (await analysisResponseDone.json()) as {
    status: string
    result_json: { overall_score: number }
  }
  expect(analysis.status).toBe('done')
  expect(analysis.result_json.overall_score).toBe(80)

  const matchResponse = await request.post(
    `/api/v1/resumes/${resume!.id}/matches`,
    { headers, data: { job_description_id: job.id } },
  )
  expect(matchResponse.status()).toBe(202)
  const matchCreated = (await matchResponse.json()) as { id: string }
  const matchResultResponse = await request.get(
    `/api/v1/analyses/${matchCreated.id}`,
    { headers },
  )
  expect(matchResultResponse.status()).toBe(200)
  const matchResult = (await matchResultResponse.json()) as {
    status: string
    result_json: { overall_match_percentage: number }
  }
  expect(matchResult.status).toBe('done')
  expect(matchResult.result_json.overall_match_percentage).toBeGreaterThan(0)

  const generatedResponse = await request.post(
    `/api/v1/resumes/${resume!.id}/generated-resumes`,
    { headers, data: { job_description_id: job.id } },
  )
  expect(generatedResponse.status()).toBe(201)
  const generated = (await generatedResponse.json()) as {
    source_resume_id: string
    content_json: { changes: unknown[] }
  }
  expect(generated.source_resume_id).toBe(resume!.id)
  expect(generated.content_json.changes).toEqual([])

  await page.getByRole('button', { name: 'Close dialog' }).click()
  await page.getByRole('button', { name: 'Delete Maya-Rivera.pdf' }).click()
  await page.getByRole('dialog', { name: 'Delete this resume?' }).getByRole(
    'button',
    { name: 'Delete resume' },
  ).click()
  await expect(page.getByRole('heading', { name: 'Your library is empty' })).toBeVisible()
  const deletedResponse = await request.get('/api/v1/resumes', { headers })
  expect(await deletedResponse.json()).toEqual([])
})
