#!/usr/bin/env python3
import os
import torch
import torch.nn as nn
import torch.optim as optim
from torch.utils.data import Dataset, DataLoader
import torchvision.models as models
import torchvision.transforms as transforms
from PIL import Image
import csv

class BehavioralCloningDataset(Dataset):
    def __init__(self, csv_file, img_dir, transform=None):
        self.img_dir = img_dir
        self.transform = transform
        self.data = []
        
        # Read the CSV file
        with open(csv_file, 'r') as f:
            reader = csv.reader(f)
            next(reader) # Skip header
            for row in reader:
                if len(row) == 3:
                    self.data.append((row[0], float(row[1]), float(row[2])))

    def __len__(self):
        return len(self.data)

    def __getitem__(self, idx):
        img_name, pan, tilt = self.data[idx]
        img_path = os.path.join(self.img_dir, img_name)
        
        # Load image
        image = Image.open(img_path).convert('RGB')
        
        if self.transform:
            image = self.transform(image)
            
        # Target: Pan and Tilt
        target = torch.tensor([pan, tilt], dtype=torch.float32)
        
        return image, target

class BehavioralCloningNet(nn.Module):
    def __init__(self):
        super(BehavioralCloningNet, self).__init__()
        # Load a pre-trained ResNet18
        self.resnet = models.resnet18(weights=models.ResNet18_Weights.DEFAULT)
        
        # Replace the fully connected layer
        num_ftrs = self.resnet.fc.in_features
        # We output 2 continuous values: pan and tilt
        self.resnet.fc = nn.Linear(num_ftrs, 2)

    def forward(self, x):
        return self.resnet(x)

def train():
    device = torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    print(f"Using device: {device}")
    
    dataset_dir = os.path.join(os.getcwd(), 'dataset')
    csv_file = os.path.join(dataset_dir, 'labels.csv')
    img_dir = os.path.join(dataset_dir, 'images')
    
    if not os.path.exists(csv_file):
        print(f"Error: Dataset not found at {csv_file}")
        return

    # Transformations for ResNet
    # We resize to 224x224 since ResNet expects it
    transform = transforms.Compose([
        transforms.Resize((224, 224)), 
        transforms.ToTensor(),
        transforms.Normalize(mean=[0.485, 0.456, 0.406],
                             std=[0.229, 0.224, 0.225])
    ])

    dataset = BehavioralCloningDataset(csv_file=csv_file, img_dir=img_dir, transform=transform)
    
    if len(dataset) == 0:
        print("Dataset is empty. Cannot start training.")
        return
        
    dataloader = DataLoader(dataset, batch_size=32, shuffle=True, num_workers=4)
    
    model = BehavioralCloningNet().to(device)
    criterion = nn.MSELoss()
    optimizer = optim.Adam(model.parameters(), lr=1e-4)
    
    num_epochs = 20
    
    for epoch in range(num_epochs):
        model.train()
        running_loss = 0.0
        
        for images, targets in dataloader:
            images = images.to(device)
            targets = targets.to(device)
            
            optimizer.zero_grad()
            
            outputs = model(images)
            loss = criterion(outputs, targets)
            loss.backward()
            optimizer.step()
            
            running_loss += loss.item() * images.size(0)
            
        epoch_loss = running_loss / len(dataset)
        print(f'Epoch [{epoch+1}/{num_epochs}], Loss: {epoch_loss:.4f}')

    # Save the trained model
    os.makedirs('models', exist_ok=True)
    torch.save(model.state_dict(), 'models/bc_model.pth')
    print("Model saved to models/bc_model.pth")

if __name__ == '__main__':
    train()
