-- MySQL dump 10.13  Distrib 8.0.46, for Win64 (x86_64)
--
-- Host: localhost    Database: campus_market
-- ------------------------------------------------------
-- Server version	8.0.46

/*!40101 SET @OLD_CHARACTER_SET_CLIENT=@@CHARACTER_SET_CLIENT */;
/*!40101 SET @OLD_CHARACTER_SET_RESULTS=@@CHARACTER_SET_RESULTS */;
/*!40101 SET @OLD_COLLATION_CONNECTION=@@COLLATION_CONNECTION */;
/*!50503 SET NAMES utf8mb4 */;
/*!40103 SET @OLD_TIME_ZONE=@@TIME_ZONE */;
/*!40103 SET TIME_ZONE='+00:00' */;
/*!40014 SET @OLD_UNIQUE_CHECKS=@@UNIQUE_CHECKS, UNIQUE_CHECKS=0 */;
/*!40014 SET @OLD_FOREIGN_KEY_CHECKS=@@FOREIGN_KEY_CHECKS, FOREIGN_KEY_CHECKS=0 */;
/*!40101 SET @OLD_SQL_MODE=@@SQL_MODE, SQL_MODE='NO_AUTO_VALUE_ON_ZERO' */;
/*!40111 SET @OLD_SQL_NOTES=@@SQL_NOTES, SQL_NOTES=0 */;

--
-- Table structure for table `admin_applications`
--

DROP TABLE IF EXISTS `admin_applications`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `admin_applications` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `reason` varchar(255) DEFAULT NULL,
  `status` varchar(20) DEFAULT '待审批',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `reviewed_at` datetime DEFAULT NULL,
  `reviewer_id` int DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_admin_applications_user` (`user_id`),
  KEY `idx_admin_applications_status` (`status`),
  CONSTRAINT `fk_admin_applications_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=5 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `admin_applications`
--

LOCK TABLES `admin_applications` WRITE;
/*!40000 ALTER TABLE `admin_applications` DISABLE KEYS */;
/*!40000 ALTER TABLE `admin_applications` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `announcements`
--

DROP TABLE IF EXISTS `announcements`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `announcements` (
  `id` int NOT NULL AUTO_INCREMENT,
  `title` varchar(100) NOT NULL,
  `content` text NOT NULL,
  `is_active` tinyint DEFAULT '1' COMMENT '1发布显示 0隐藏',
  `created_by` int NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_announcements_active_created` (`is_active`,`created_at`),
  KEY `idx_announcements_creator` (`created_by`),
  CONSTRAINT `fk_announcements_creator` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=4 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `announcements`
--

LOCK TABLES `announcements` WRITE;
/*!40000 ALTER TABLE `announcements` DISABLE KEYS */;
INSERT INTO `announcements` VALUES (3,'诶 云朵','哒哒哒哒哒好想玩原神\r\n当当当当当看精彩纷纷',1,6,'2026-12-18 19:28:11','2026-12-18 19:28:11');
/*!40000 ALTER TABLE `announcements` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `categories`
--

DROP TABLE IF EXISTS `categories`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `categories` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(50) NOT NULL COMMENT '分类名',
  `description` varchar(100) DEFAULT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=10 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `categories`
--

LOCK TABLES `categories` WRITE;
/*!40000 ALTER TABLE `categories` DISABLE KEYS */;
INSERT INTO `categories` VALUES (1,'教材资料','课本、考研资料、笔记'),(2,'数码外设','鼠标、键盘、耳机、支架'),(3,'生活杂物','台灯、收纳、雨伞、小电器'),(4,'文体器材','球拍、跳绳、滑板、乐器'),(9,'游戏好物','周边、代打、游戏物品交易');
/*!40000 ALTER TABLE `categories` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `comments`
--

DROP TABLE IF EXISTS `comments`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `comments` (
  `id` int NOT NULL AUTO_INCREMENT,
  `item_id` int NOT NULL,
  `user_id` int NOT NULL,
  `content` text NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `image_path` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `fk_comments_item` (`item_id`),
  KEY `fk_comments_user` (`user_id`),
  CONSTRAINT `fk_comments_item` FOREIGN KEY (`item_id`) REFERENCES `items` (`id`),
  CONSTRAINT `fk_comments_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=20 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `comments`
--

LOCK TABLES `comments` WRITE;
/*!40000 ALTER TABLE `comments` DISABLE KEYS */;
INSERT INTO `comments` VALUES (1,8,5,'不额外加糖太淡了','2026-12-18 15:22:37',NULL),(19,51,6,'你有电脑你不玩原神？','2026-12-18 19:24:32',NULL);
/*!40000 ALTER TABLE `comments` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `favorites`
--

DROP TABLE IF EXISTS `favorites`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `favorites` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `item_id` int NOT NULL,
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_item` (`user_id`,`item_id`),
  KEY `fk_favorites_item` (`item_id`),
  CONSTRAINT `fk_favorites_item` FOREIGN KEY (`item_id`) REFERENCES `items` (`id`),
  CONSTRAINT `fk_favorites_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=23 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `favorites`
--

LOCK TABLES `favorites` WRITE;
/*!40000 ALTER TABLE `favorites` DISABLE KEYS */;
INSERT INTO `favorites` VALUES (1,3,7,'2026-12-18 11:35:38'),(2,3,6,'2026-12-18 14:04:12'),(3,6,10,'2026-12-18 14:22:25'),(4,5,10,'2026-12-18 15:13:41'),(5,7,10,'2026-12-18 15:39:34'),(6,7,11,'2026-12-18 16:12:21'),(21,6,12,'2026-12-18 18:47:20'),(22,64,51,'2026-12-18 19:22:18');
/*!40000 ALTER TABLE `favorites` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `items`
--

DROP TABLE IF EXISTS `items`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `items` (
  `id` int NOT NULL AUTO_INCREMENT,
  `title` varchar(100) NOT NULL COMMENT '物品名称',
  `category_id` int NOT NULL,
  `seller_id` int NOT NULL,
  `price` decimal(10,2) NOT NULL COMMENT '价格',
  `stock` int DEFAULT '1' COMMENT '库存',
  `item_condition` varchar(50) DEFAULT NULL COMMENT '成色',
  `status` varchar(20) DEFAULT '在售' COMMENT '在售/已预订/已售出',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  `image_path` varchar(255) DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `category_id` (`category_id`),
  KEY `seller_id` (`seller_id`),
  CONSTRAINT `items_ibfk_1` FOREIGN KEY (`category_id`) REFERENCES `categories` (`id`),
  CONSTRAINT `items_ibfk_2` FOREIGN KEY (`seller_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=52 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `items`
--

LOCK TABLES `items` WRITE;
/*!40000 ALTER TABLE `items` DISABLE KEYS */;
INSERT INTO `items` VALUES (1,'高等数学同济第七版教材',1,1,15.00,0,'九成新，少量笔记','已售出','2026-12-17 23:14:39',NULL),(2,'考研英语历年真题试卷',1,2,20.00,0,'全新未写','已售出','2026-12-17 23:14:39',NULL),(3,'罗技无线鼠标',2,1,45.00,0,'八成新','已售出','2026-12-17 23:14:39',NULL),(4,'宿舍护眼台灯',3,4,30.00,0,'九成新','已售出','2026-12-17 23:14:39',NULL),(5,'羽毛球拍一对',4,3,50.00,0,'七成新','已售出','2026-12-17 23:14:39','uploads/20261218113948_882_9_1797565211_0de98d10f240.jpg'),(6,'终末地白名单3.0卡缪',9,3,120.00,1,'仅拆盒','在售','2026-12-18 00:22:39','uploads/20261218113418_881_9_1797564879_6f3c222d67b4.jpg'),(7,'马克思主义原理',1,5,10.00,2,'九九成稀罕物','在售','2026-12-18 00:44:28','uploads/20261218113209_880_9_1797564767_ddb40b624601.jpg'),(8,'茉莉奶绿不额外加糖',3,6,5.00,0,'没喝','已售出','2026-12-18 12:13:45','uploads/20261218121226_883_9_1797567225_f17d4f1a237e.jpg'),(9,'终末地插画集',9,8,90.00,1,'99新','在售','2026-12-18 13:08:58','uploads/IMG_20261129_210007_1797570538_4313067bf7ce.jpg'),(10,'原神代肝过女皇投票牺牲剧情',9,3,10.00,10,'不会荣浩','在售','2026-12-18 14:17:16','uploads/Screenshot_2026-12-16-10-16-57-963_com.m_1797574636_59e18800e8db.jpg'),(11,'瓦代打上超凡战绩可查',9,6,10.00,8,'先到先得','在售','2026-12-18 15:41:46','uploads/wx_camera_1797088841756_1797579706_257005dab55f.jpg'),(12,'原神深渊代打，暴力炸',9,7,10.00,9,'少量笔记','在售','2026-12-18 16:36:18','uploads/Screenshot_20261218_163239_1797582978_16cb23b38937.jpg'),(51,'AAA鸣潮深塔代打',9,64,0.01,114513,'女大自用99新','在售','2026-12-18 19:21:29','uploads/mmexport1797592864071_1797592928_f49504c10ba3.jpg');
/*!40000 ALTER TABLE `items` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `messages`
--

DROP TABLE IF EXISTS `messages`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `messages` (
  `id` int NOT NULL AUTO_INCREMENT,
  `sender_id` int NOT NULL,
  `receiver_id` int NOT NULL,
  `item_id` int DEFAULT NULL,
  `content` text NOT NULL,
  `is_read` tinyint DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_messages_sender` (`sender_id`),
  KEY `fk_messages_receiver` (`receiver_id`),
  CONSTRAINT `fk_messages_receiver` FOREIGN KEY (`receiver_id`) REFERENCES `users` (`id`),
  CONSTRAINT `fk_messages_sender` FOREIGN KEY (`sender_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=20 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `messages`
--

LOCK TABLES `messages` WRITE;
/*!40000 ALTER TABLE `messages` DISABLE KEYS */;
INSERT INTO `messages` VALUES (1,3,5,7,'能便宜点不？拼多多才4块钱一本',1,'2026-12-18 11:36:03'),(2,7,6,8,'扣信誉分啊喂，没有收到货物www',1,'2026-12-18 13:12:28'),(3,6,7,8,'卡了',1,'2026-12-18 13:18:41'),(4,5,3,7,'那你去pdd买去吧',1,'2026-12-18 15:14:14'),(5,7,3,10,'能加整个至冬吗',1,'2026-12-18 15:41:32'),(6,7,6,11,'主播炸单了怎么办',1,'2026-12-18 15:46:02'),(7,3,7,10,'得加钱',1,'2026-12-18 15:50:07'),(8,6,7,11,'目前一单都没炸过',1,'2026-12-18 16:02:08'),(9,7,6,11,'这叫一单都接住',1,'2026-12-18 16:08:06'),(10,7,6,11,'都没',1,'2026-12-18 16:13:37'),(11,7,3,10,'纳尼，20干嘛',0,'2026-12-18 16:14:12'),(12,6,7,11,'不要质疑主播的实力',1,'2026-12-18 16:18:00'),(13,6,7,11,'主播是职业选手',1,'2026-12-18 16:18:19'),(14,7,6,11,'主播我下单了，什么时候上号',1,'2026-12-18 16:25:43'),(15,6,7,11,'无畏契约倒闭的时候我帮你打',1,'2026-12-18 16:30:31'),(16,7,6,11,'纳尼',1,'2026-12-18 16:35:00'),(19,6,7,12,'你有电脑你不玩鸣潮？',0,'2026-12-18 18:48:37');
/*!40000 ALTER TABLE `messages` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `notifications`
--

DROP TABLE IF EXISTS `notifications`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `notifications` (
  `id` int NOT NULL AUTO_INCREMENT,
  `user_id` int NOT NULL,
  `item_id` int DEFAULT NULL,
  `title` varchar(100) DEFAULT NULL,
  `content` varchar(255) DEFAULT NULL,
  `link_url` varchar(255) DEFAULT NULL,
  `is_read` tinyint DEFAULT '0',
  `created_at` datetime DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_notifications_user_read` (`user_id`,`is_read`),
  KEY `idx_notifications_item` (`item_id`),
  CONSTRAINT `fk_notifications_user` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=26 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `notifications`
--

LOCK TABLES `notifications` WRITE;
/*!40000 ALTER TABLE `notifications` DISABLE KEYS */;
INSERT INTO `notifications` VALUES (25,64,51,'你关注的商品有新评论','你收藏的商品「AAA鸣潮深塔代打」有新评论','/item/51',0,'2026-12-18 19:24:32');
/*!40000 ALTER TABLE `notifications` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `orders`
--

DROP TABLE IF EXISTS `orders`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `orders` (
  `id` int NOT NULL AUTO_INCREMENT,
  `item_id` int NOT NULL,
  `buyer_id` int NOT NULL,
  `quantity` int DEFAULT '1',
  `total_price` decimal(10,2) NOT NULL,
  `order_status` varchar(20) DEFAULT '待付款',
  `order_time` datetime DEFAULT CURRENT_TIMESTAMP,
  `expires_at` datetime DEFAULT NULL,
  `seller_confirmed` tinyint DEFAULT '0',
  PRIMARY KEY (`id`),
  KEY `item_id` (`item_id`),
  KEY `buyer_id` (`buyer_id`),
  KEY `idx_orders_status_expires` (`order_status`,`expires_at`),
  CONSTRAINT `orders_ibfk_1` FOREIGN KEY (`item_id`) REFERENCES `items` (`id`),
  CONSTRAINT `orders_ibfk_2` FOREIGN KEY (`buyer_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=47 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `orders`
--

LOCK TABLES `orders` WRITE;
/*!40000 ALTER TABLE `orders` DISABLE KEYS */;
INSERT INTO `orders` VALUES (1,4,5,1,30.00,'已失效','2026-12-18 10:31:50','2026-12-18 10:51:50',0),(2,5,6,1,50.00,'已失效','2026-12-18 10:38:48','2026-12-18 10:58:48',0),(3,1,3,1,15.00,'已失效','2026-12-18 11:37:02','2026-12-18 11:57:02',0),(4,2,3,1,20.00,'已失效','2026-12-18 11:40:43','2026-12-18 12:00:43',0),(5,3,6,1,45.00,'交易成功','2026-12-18 12:10:48',NULL,1),(6,8,7,1,5.00,'交易成功','2026-12-18 13:03:48',NULL,1),(7,7,7,1,10.00,'已失效','2026-12-18 13:07:01','2026-12-18 13:27:01',0),(8,5,6,1,50.00,'交易成功','2026-12-18 15:18:28',NULL,1),(9,10,7,1,10.00,'已失效','2026-12-18 15:39:57','2026-12-18 15:59:57',0),(10,11,7,1,10.00,'已失效','2026-12-18 15:45:37','2026-12-18 16:05:37',0),(11,11,7,1,10.00,'交易成功','2026-12-18 16:12:25',NULL,1),(46,51,6,1,0.01,'待卖家确认','2026-12-18 19:34:53','2026-12-18 19:54:53',0);
/*!40000 ALTER TABLE `orders` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `site_settings`
--

DROP TABLE IF EXISTS `site_settings`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `site_settings` (
  `setting_key` varchar(64) NOT NULL,
  `setting_value` varchar(255) NOT NULL,
  `updated_at` datetime DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  PRIMARY KEY (`setting_key`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `site_settings`
--

LOCK TABLES `site_settings` WRITE;
/*!40000 ALTER TABLE `site_settings` DISABLE KEYS */;
INSERT INTO `site_settings` VALUES ('pay_qr_path','static/uploads/pay_qr_admin.jpg','2026-12-18 11:30:07');
/*!40000 ALTER TABLE `site_settings` ENABLE KEYS */;
UNLOCK TABLES;

--
-- Table structure for table `users`
--

DROP TABLE IF EXISTS `users`;
/*!40101 SET @saved_cs_client     = @@character_set_client */;
/*!50503 SET character_set_client = utf8mb4 */;
CREATE TABLE `users` (
  `id` int NOT NULL AUTO_INCREMENT,
  `username` varchar(50) NOT NULL COMMENT '昵称',
  `student_id` varchar(30) DEFAULT NULL COMMENT '学号',
  `contact` varchar(50) DEFAULT NULL COMMENT '联系方式',
  `credit_score` int DEFAULT '100' COMMENT '信用分',
  `password_hash` varchar(255) NOT NULL,
  `is_admin` tinyint DEFAULT '0',
  PRIMARY KEY (`id`)
) ENGINE=InnoDB AUTO_INCREMENT=65 DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
/*!40101 SET character_set_client = @saved_cs_client */;

--
-- Dumping data for table `users`
--

LOCK TABLES `users` WRITE;
/*!40000 ALTER TABLE `users` DISABLE KEYS */;
INSERT INTO `users` VALUES (1,'计算机二班小明','2025001','wx:xiaoming01',100,'scrypt:32768:8:1$MTDklgKbcAQzQf6q$37fcba4132363b043655aad2da356de63247ae64aea257d3926c8ff7d5fb9565142c253bdac3505510f3019fab62cc664fc20e6b680f7d9aa9fc95a996f7c018',0),(2,'考研人小李','2025002','wx:xiaoli02',98,'scrypt:32768:8:1$HFDVaNxI2osYFstG$88f9b6813564b72f451129bd51258d42ee77757db80f4fd952f5168a6255ddbe4a4bcdd69099ef3dcc51fac1961c2eee2e7db09190fd4c85ee092a141ae4a871',0),(3,'数院小张','2025003','wx:xiaozhang03',95,'scrypt:32768:8:1$yp5xafMAQ9gbfPUU$06b70b78cd48197b5ebba84114e76c82f96a1987fd7bea1e4cb142fc5d66ac1a6e5768a85694786cdcd60515a5550e8906a0b9728a34422eb9e357e8862d3e6c',0),(4,'宿舍收闲置小王','2025004','wx:xiaowang04',92,'scrypt:32768:8:1$VHL5LmrXpvKbGFXA$306e877e842f30f7508e1ff917ae1b3c54392d454d5b127fba16165f5d1f3cc31c5c7a98ce41261b57b3de138385ed7b8e787b48e0672619ecc1c301959d6d7b',0),(5,'马斯克','2025123',NULL,100,'scrypt:32768:8:1$SkWvM54J0SI1tJYq$8275eae9b8cf154739a26e29c2ae3ff648b243cdd03e923a05f5d790489a62733f2a0160a78edcbf21d0722df3aea81284271af567107100fb1525c5232736c3',0),(6,'admin',NULL,NULL,100,'scrypt:32768:8:1$vnOJTULE6xnZ3BVg$d96a737ad5b0903edb5d41fd357a07a9088a0b26373adfa5121706f6014e99d8b839f97c3cbe6166a13b4548bd05230e516137e48b0ac2b696e955fa5926553c',1),(7,'lyhy',NULL,NULL,100,'scrypt:32768:8:1$7OAG7aw2QBspZkp9$3cb1c44e5355b7d608964489652e2771418448d25315214a655c9c4f0189f65b4e908447e12ba4d051209e59357656f3ad3bf57174d701ea39f376e31113e7dd',0),(8,'特朗普','2025666',NULL,100,'scrypt:32768:8:1$iNqBf1xHY2mJ1Y1d$5860a1709b3737dad2a0735b14d61fef628fc55bfe26d7d8776f87a5f4f42fb79ff21b5e899c1c1d5a82f83d4a811958c84bdc205c0f342bedc818bb4a870794',0),(9,'yt',NULL,NULL,100,'scrypt:32768:8:1$TNoZMdCHhLZ1TP0W$0089b2790e7a2368e5471f546743ebf3bc46f056749509fc991dc6974d98216198052e7d06fa4b8425628018427b34ef770224030bafe74f3d9180af78f2467e',0),(64,'鸣潮高手','114514','1219859039',100,'scrypt:32768:8:1$9Jqt5iyG3eBFpufK$a5498840823f7d638249bf1097f9b7059f765a7381fd4c967eaaade58573e07e22735cce0c4578e193df4873a24a41dc64ab46e8b4dd3dee16aae5f3cef1398b',0);
/*!40000 ALTER TABLE `users` ENABLE KEYS */;
UNLOCK TABLES;
/*!40103 SET TIME_ZONE=@OLD_TIME_ZONE */;

/*!40101 SET SQL_MODE=@OLD_SQL_MODE */;
/*!40014 SET FOREIGN_KEY_CHECKS=@OLD_FOREIGN_KEY_CHECKS */;
/*!40014 SET UNIQUE_CHECKS=@OLD_UNIQUE_CHECKS */;
/*!40101 SET CHARACTER_SET_CLIENT=@OLD_CHARACTER_SET_CLIENT */;
/*!40101 SET CHARACTER_SET_RESULTS=@OLD_CHARACTER_SET_RESULTS */;
/*!40101 SET COLLATION_CONNECTION=@OLD_COLLATION_CONNECTION */;
/*!40111 SET SQL_NOTES=@OLD_SQL_NOTES */;

-- Dump completed on 2026-12-18 22:01:01
