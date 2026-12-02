# Hướng dẫn Deploy MoMo AgentShield lên AWS EC2 + GitHub Actions

Hướng dẫn này giúp đưa **MoMo AgentShield** lên **AWS EC2** với **HTTPS thật (Let's Encrypt tự động, không cảnh báo trình duyệt)** và **GitHub Actions tự động deploy** mỗi khi push code lên nhánh `main`.

---

## Bước 1: Tạo máy chủ AWS EC2 (3 phút)
1. Vào **AWS Console → EC2 → Launch Instance**.
2. Cấu hình:
   - **Name:** `momo-agentshield`
   - **OS Image:** **Ubuntu Server 24.04 LTS** (64-bit x86)
   - **Instance type:** `t3.small` (2 vCPU, 2 GB RAM — build Docker mượt; nếu dùng Free Tier có thể chọn `t2.micro` hoặc `t3.micro` và tạo thêm 2GB swap)
   - **Key pair:** Tạo mới (tải file `.pem`, chọn định dạng `.pem`)
   - **Storage:** `20 GiB` gp3
   - **Network / Security Group:** Mở đủ 3 cổng:
     - `SSH (22)` — từ My IP (hoặc `0.0.0.0/0` để GitHub Actions SSH vào deploy)
     - `HTTP (80)` — `0.0.0.0/0` *(bắt buộc cho Caddy cấp chứng chỉ Let's Encrypt)*
     - `HTTPS (443)` — `0.0.0.0/0`
3. Bấm **Launch Instance** và ghi lại **Public IPv4 address** (ví dụ: `54.169.12.34`).

> **Mẹo không cần mua tên miền:** Dùng ngay tên miền miễn phí `sslip.io` từ IP của EC2!  
> Ví dụ IP là `54.169.12.34` → tên miền của chị là **`54-169-12-34.sslip.io`** → link live cho BGK sẽ là **`https://54-169-12-34.sslip.io`** (có ổ khóa HTTPS xanh chuẩn Let's Encrypt!).

---

## Bước 2: Cài Docker & khởi chạy lần đầu trên EC2 (3 phút)
SSH vào EC2 (`ssh -i <key.pem> ubuntu@<EC2_IP>`) rồi chạy:

```bash
# 1. Cài Docker + Docker Compose
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker ubuntu
newgrp docker

# 2. (Chỉ cần nếu dùng t2.micro/t3.micro 1GB RAM) Tạo 2GB Swap cho build mượt
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab

# 3. Clone mã nguồn vào /opt/MoMo-AgentShield
sudo mkdir -p /opt/MoMo-AgentShield && sudo chown ubuntu:ubuntu /opt/MoMo-AgentShield
git clone https://github.com/nhuY02/MoMo-AgentShield.git /opt/MoMo-AgentShield
cd /opt/MoMo-AgentShield

# 4. Tạo file .env từ mẫu và điền thông tin (API key LLM, SMTP Gmail, và AGENTSHIELD_DOMAIN)
cp .env.example .env
nano .env
```

Trong file `.env` trên EC2, chị nhớ thêm/điền đủ các dòng sau:
```env
AGENTSHIELD_DOMAIN=54-169-12-34.sslip.io
AGENTSHIELD_LLM_MODE=provider
AGENTSHIELD_OFFER_SIGNING_SEED=<copy từ .env máy chị>
# Điền các biến ASSISTANT_LLM_*, CHECKER_LLM_*, SMTP_* giống máy local của chị
```

Sau đó bấm `Ctrl + O`, `Enter`, `Ctrl + X` để lưu rồi khởi chạy:
```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d --wait
```

Chờ ~1 phút, mở trình duyệt vào **`https://54-169-12-34.sslip.io`** — web đã live với ổ khóa HTTPS xanh!

---

## Bước 3: Bật GitHub Actions tự động Deploy khi Push code
Workflow đã được tạo sẵn tại `.github/workflows/deploy-aws.yml`. Chị chỉ cần vào:
**GitHub Repo → Settings → Secrets and variables → Actions → New repository secret** và thêm 3 secret:

| Tên Secret | Giá trị |
|---|---|
| `EC2_HOST` | Public IP của EC2 (ví dụ `54.169.12.34`) |
| `EC2_USER` | `ubuntu` |
| `EC2_SSH_KEY` | Toàn bộ nội dung file `.pem` tải ở Bước 1 (từ `-----BEGIN...` đến `-----END...`) |

Từ lúc này, mỗi lần push code lên nhánh `main` (hoặc bấm **Run workflow** trong tab **Actions** trên GitHub), GitHub Actions sẽ tự động lint/build frontend và deploy thẳng lên AWS EC2!
