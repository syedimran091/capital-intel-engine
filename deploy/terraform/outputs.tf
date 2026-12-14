output "ecr_url" { value = aws_ecr_repository.cie.repository_url }
output "eks_cluster" { value = module.eks.cluster_name }
output "db_endpoint" { value = aws_db_instance.pg.address }
output "db_secret_arn" { value = aws_db_instance.pg.master_user_secret[0].secret_arn }
output "redis_endpoint" { value = aws_elasticache_replication_group.redis.primary_endpoint_address }
output "kafka_cluster_arn" { value = aws_msk_serverless_cluster.kafka.arn }
output "seed_bucket" { value = aws_s3_bucket.seeds.id }
