# W4 AI RAG on AWS Bedrock

Skeleton du an RAG dung Python app, AWS Bedrock Knowledge Base va Terraform.

## Cau truc

```text
app/      Python application
infra/    Terraform infrastructure files
docs/     Evidence markdown
scripts/  Bash helper scripts
```

## Chay local

1. Tao virtual environment:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

2. Tao file cau hinh:

```bash
cp .env.example .env
```

3. Dien cac bien trong `.env`:

```text
AWS_REGION=us-east-1
BEDROCK_MODEL_ID=anthropic.claude-3-haiku-20240307-v1:0
BEDROCK_KB_ID=<knowledge-base-id>
MONITORING_API_URL=http://localhost:8000
SQLITE_DB_PATH=./data_package/scripts/geekbrain.db
```

4. Chay CLI local:

```bash
python -m app.main --level L1
```

Neu Windows chua map lenh `python`, dung:

```bash
py -m app.main --level L1
```

5. Chay L2 voi retrieval `top_k=10` va conflict resolution:

```bash
python -m app.main --level L2
```

6. Chay demo questions:

```bash
python -m app.main --level L2 --demo
```

Demo questions:

- Who is the Team Platform lead?
- What is PaymentGW's API rate limit?

Ung dung khong hardcode cau tra loi. CLI retrieve chunks tu Bedrock Knowledge Base, dua chunks vao Claude qua Amazon Bedrock, va yeu cau cite source document trong cau tra loi.

## Chay L3 tools

L3 route cau hoi theo loai du lieu:

- `cost`, `history`, `SLA` dung structured tools tren SQLite/API incident.
- `current`, `now`, `live`, `status`, `latency hien tai` dung Monitoring API.
- `policy`, `team`, `docs` dung RAG tren Bedrock Knowledge Base.

Tao SQLite demo database:

```bash
python data_package/scripts/seed_data.py --db-type sqlite --sqlite-path data_package/scripts/geekbrain.db
```

Chay Monitoring API local:

```bash
uvicorn data_package.scripts.monitoring_api:app --reload --port 8000
```

Chay demo L3:

```bash
python -m app.main --level L3 --demo
```

Demo L3 questions:

- What was PaymentGW's total infrastructure cost in Q1 2026?
- What is PaymentGW's current p99 latency?
- Is NotificationSvc meeting its SLA targets?

## Deploy infra

1. Dang nhap AWS va chon account dung cho lab:

```bash
aws sts get-caller-identity
```

2. Khoi tao Terraform:

```bash
cd infra
terraform init
```

3. Xem ke hoach thay doi:

```bash
terraform plan \
  -var="aws_region=us-east-1" \
  -var="project_name=w4-ai-rag"
```

4. Deploy:

```bash
terraform apply \
  -var="aws_region=us-east-1" \
  -var="project_name=w4-ai-rag"
```

Terraform tao cac resource sau:

- S3 bucket de upload markdown docs cho Knowledge Base.
- IAM role/policy cho Bedrock Knowledge Base doc S3 va invoke embedding model.
- DynamoDB table `w4-ai-memory` voi partition key `session_id`.

Sau khi apply, lay output:

```bash
terraform output
```

## Tao Bedrock Knowledge Base thu cong

Mot so phien ban AWS provider/lab environment chua on dinh cho toan bo Bedrock Knowledge Base resource. Vi vay Terraform trong repo nay tao phan nen tang S3, IAM va DynamoDB; Knowledge Base duoc tao thu cong tren AWS Console.

1. Vao AWS Console tai region `us-east-1`.
2. Mo Amazon Bedrock, bat model access cho embedding model neu chua bat.
3. Vao Knowledge Bases, chon Create knowledge base.
4. Chon S3 data source va nhap bucket tu output `kb_bucket_name`.
5. Chon IAM role tu output `bedrock_kb_role_arn`.
6. Chon embedding model, mac dinh trong Terraform la `amazon.titan-embed-text-v2:0`.
7. Hoan tat tao Knowledge Base va sync data source.
8. Copy Knowledge Base ID vao `.env` tai bien `BEDROCK_KB_ID`.

## Ghi chu cho sinh vien

- `app/config.py` doc cau hinh tu bien moi truong.
- `app/rag.py` goi Bedrock Knowledge Base Retrieve API va tao prompt RAG L1/L2.
- `app/bedrock_client.py` goi Claude qua Amazon Bedrock Runtime.
- `app/main.py` la CLI layer, log question, retrieved sources, top chunks va final answer.
- `infra/` tao S3, IAM va DynamoDB. Bedrock Knowledge Base tao thu cong de tranh loi khac biet provider trong lab.
