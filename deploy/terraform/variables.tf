variable "region" {
  type    = string
  default = "ap-south-1"
}

variable "env" {
  type    = string
  default = "dev"
}

variable "db_instance_class" {
  type    = string
  default = "db.t4g.micro"
}

variable "api_url" {
  description = "Public URL of the API (the ALB created by the k8s Ingress)"
  type        = string
  default     = "https://cie.example.com"
}
